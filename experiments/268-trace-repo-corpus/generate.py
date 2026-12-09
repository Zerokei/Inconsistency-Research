"""Generate & compile the author's standalone candidates using the original prompts."""
import argparse
import fcntl
import hashlib
import json
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from identify import ARM, COMPLETE, REFLECT, UP, call, init, packed, read
from API_call import extract_solidity_code
from static_analysis import get_version
from sol_code_extract import extract_solidity_code as extract_repair
from compilers import compiler_for

STORE=Path('/private/tmp/trace179-venv/.solc-select/artifacts')


def jobs(before=None):
    result={}
    for f in sorted((ARM/'files').glob('*.json.gz')):
        if before is not None and f.stat().st_mtime>before:continue
        source=read(f)
        for row in source['candidates']:
            key=hashlib.sha256(json.dumps([source['name'],row['name'],row['snippet']],ensure_ascii=False).encode()).hexdigest()[:24]
            result.setdefault(key,(row['name'],row['snippet'],source['name']))
    return result


def generated(key,name,snippet):
    out=ARM/'completion'/(key+'.json.gz')
    if out.exists(): return read(out)
    refs=[]
    for attempt in range(4):
        ref,response=call('CodeCompletion',eval(COMPLETE,{'__builtins__':{}},{'code_content':snippet}), attempt)
        refs.append(ref)
        code=extract_solidity_code(response)
        if code: break
    data=dict(refs=refs,code=code,status='generated' if code else 'no_solidity_fence')
    packed(out,data)
    return data


def unsafe_import(code,source_dir,workspace):
    # Package and ordinary relative imports resolve only in an empty per-job directory.
    # Avoid exposing arbitrary host paths to generated Solidity.
    lex=re.compile(r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\bimport\b|;""",re.S)
    inside=False
    for token in lex.finditer(code):
        val=token[0]
        if val=='import':inside=True
        elif val==';':inside=False
        elif inside and val[0] in ('"',"'"):
            path=val[1:-1]
            if not re.fullmatch(r'[A-Za-z0-9_@.][A-Za-z0-9_@./-]*',path) or not (source_dir/path).resolve().is_relative_to(workspace.resolve()):
                return True
    return False


def generate_one(job):
    key,(name,snippet,source_name)=job
    out=ARM/'generated'/(key+'.json.gz')
    if out.exists() and read(out)['status'] not in ('compiler_unavailable','external_import_in_generated_unit','compiler_process_failure','out_of_scope_import'):return
    data=generated(key,name,snippet)
    code=data['code']
    row=dict(key=key,name=name,source_name=source_name,completion=data['refs'],repairs=[],status=data['status'])
    if code:
        # Preserve upstream relative paths in solc diagnostics and repair prompts.
        relative=Path('sol_code/repo')/key/Path(source_name).with_suffix('')/(name+'.sol')
        with tempfile.TemporaryDirectory(prefix='trace268-') as tmp:
            source=Path(tmp)/relative
            source.parent.mkdir(parents=True)
            source.write_text(code)
            version=get_version(source) or '0.8.0'
            binary=compiler_for(version,install=True)
            row['compile_version']=version
            if not binary.is_file():
                row['status']='compiler_unavailable'
            else:
                for turn in range(1,7):
                    if unsafe_import(code,source.parent,Path(tmp)):
                        row['status']='out_of_scope_import'
                        break
                    source.write_text(code)
                    comp=subprocess.run([str(binary),str(relative)],capture_output=True,text=True,cwd=tmp,timeout=45)
                    if comp.returncode==0:
                        row['status']='compiled'
                        break
                    if 'Error: ' not in comp.stderr:
                        row['compiler_stderr']=comp.stderr[-2400:]
                        row['compiler_returncode']=comp.returncode
                        row['status']='native_unrecognized_compile_error'
                        break
                    ctx=dict(code=code,message=comp.stderr,file=name+'.sol')
                    ref,response=call('SelfReflection',eval(REFLECT,{'__builtins__':{}},ctx),turn)
                    row['repairs'].append(ref)
                    code=extract_repair(response) or code
                else:
                    row['status']='repair_limit'
                row['final_version']=version
    row['code']=code
    packed(out,row)


def safe(job):
    key,_=job
    try:
        lock_dir=Path('/private/tmp/trace268-locks')
        lock_dir.mkdir(exist_ok=True)
        with (lock_dir/('job-'+key)).open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            generate_one(job)
    except (ValueError,KeyError,TypeError,subprocess.SubprocessError) as e:
        packed(ARM/'generated'/(key+'.json.gz'),dict(key=key,status='generation_failed',reason=str(e)[:350]))
    except Exception as err:
        print(key,type(err).__name__,str(err)[:180],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--workers',type=int,default=12)
    p.add_argument('--order',choices=('forward','reverse'),default='forward')
    p.add_argument('--after-first-completion',action='store_true')
    a=p.parse_args()
    init()
    tasks=list(jobs().items())
    if a.after_first_completion:
        cutoff=min(f.stat().st_mtime for f in (ARM/'completion').glob('*.gz'))
        earlier=jobs(before=cutoff)
        tasks=[t for t in tasks if t[0] not in earlier]
    if a.order=='reverse': tasks.reverse()
    print('queued',len(tasks),flush=True)
    with ThreadPoolExecutor(a.workers) as pool: list(pool.map(safe,tasks))
