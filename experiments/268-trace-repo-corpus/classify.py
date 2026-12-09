"""Run TRACE's original DApp static classifier locally in isolated compiler directories."""
import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from generate import ARM, STORE, UP, packed, read
from transport import PLAN
from compilers import compiler_for
import static_analysis
import vul_detect

VENV=STORE.parents[1]


def bounded_chain(edges,start):
    path,seen,node=dict(edges),set(),start
    while node in path:
        if node in seen: raise RuntimeError('upstream CFG traversal cycle')
        seen.add(node)
        node=path[node]
    return ORIGINAL_CHAIN(edges,start)


ORIGINAL_CHAIN=vul_detect.build_chain_from_edges


def retry_static(row):
    if row.get('generation')=='compiled' and row.get('result')=='unknown' and 'subprocess_failures' not in row:return True
    if 'Resource temporarily unavailable' in str(row):return True
    if row.get('generation')=='native_unrecognized_compile_error' and row.get('status')=='generation_failure':return True
    missing=re.search(r'compiler unavailable ([0-9.]+)',row.get('error',''))
    return bool(missing and compiler_for(missing[1]).is_file())


def classify(path):
    key=path.name.split('.')[0]
    out=ARM/'static'/(key+'.json.gz')
    if out.exists():
        old=read(out)
        if not retry_static(old) and old['generation']==read(path)['status']:return
        archive=ARM/'infrastructure'/out.name
        archive.parent.mkdir(exist_ok=True)
        if not archive.exists():archive.write_bytes(out.read_bytes())
    data=read(path)
    result=dict(key=key,generation=data['status'],result=None)
    if data['status'] not in ('compiled','repair_limit','native_unrecognized_compile_error'):
        result['status']='generation_failure'
        packed(out,result)
        return
    result['subprocess_failures']=[]
    stdout=io.StringIO()
    original=Path.cwd()
    native_run=subprocess.run
    native_detect=vul_detect.detect
    scratch={}
    def observe(contract,mode):
        def trace(frame,event,value):
            if event=='return' and frame.f_code is native_detect.__code__:
                result['return_line']=frame.f_lineno
                result['modifiers']=[m.get_name() for m in frame.f_locals.get('modifiers',[])]
        sys.setprofile(trace)
        try:return native_detect(contract,mode)
        finally:sys.setprofile(None)
    try:
        with tempfile.TemporaryDirectory(prefix='trace268-static-') as tmp:
            os.chdir(tmp)
            src=Path('sol_code/repo')/key/Path(data['source_name']).with_suffix('')/(data['name']+'.sol')
            src.parent.mkdir(parents=True)
            src.write_text(data['code'])
            compiler=Path(tmp)/'bin/solc'
            compiler.parent.mkdir()
            subenv=dict(os.environ,PATH=str(compiler.parent)+':'+str(VENV/'bin')+':'+os.environ['PATH'])
            def execute(cmd,*args,**kwargs):
                if cmd[:2]==['solc-select','use']:
                    version=cmd[2]
                    if not version: raise ValueError('unparsed compiler version')
                    exe=compiler_for(version)
                    if not exe.is_file():raise RuntimeError('compiler unavailable '+version)
                    if not compiler.is_symlink() or compiler.readlink()!=exe:
                        compiler.unlink(missing_ok=True)
                        compiler.symlink_to(exe)
                    return subprocess.CompletedProcess(cmd,0)
                # Repeated CFG calls read the same immutable final source.
                cache_key=tuple(cmd)
                if cache_key not in scratch:
                    for retry in range(6):
                        try:
                            scratch[cache_key]=native_run(cmd,*args,**kwargs,env=subenv,timeout=60)
                            process=scratch[cache_key]
                            if process.returncode:
                                stderr=(process.stderr or '')[-1800:]
                                if 'Resource temporarily unavailable' in stderr and retry<5:
                                    time.sleep(1+retry)
                                    continue
                                result['subprocess_failures'].append(dict(program=cmd[0],returncode=process.returncode,stderr=stderr))
                            break
                        except BlockingIOError:
                            if retry==5: raise
                            time.sleep(1+retry)
                return scratch[cache_key]
            with redirect_stdout(stdout), patch.object(subprocess,'run',execute), patch.object(vul_detect,'build_chain_from_edges',bounded_chain),patch.object(static_analysis,'detect',observe):
                static_analysis.StaticAnalysis('sol_code','dapp')
            raw=Path(str(src).replace('sol_code/','result/')).with_suffix('.res')
            if raw.exists():
                result['result']=raw.read_text().strip()
                result['status']='unknown' if result['result']=='unknown' else 'decision'
            else:result['status']='native_no_result'
    except Exception as err:
        result.update(status='analysis_failure',error=type(err).__name__+' '+str(err)[:320])
    finally:os.chdir(original)
    result['log']=stdout.getvalue()[-2000:]
    packed(out,result)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--workers',type=int,default=6)
    cli.add_argument('--watch',action='store_true')
    args=cli.parse_args()
    for name,digest in PLAN['upstream_sources'].items():
        assert hashlib.sha256((UP/name).read_bytes()).hexdigest()==digest
    with ProcessPoolExecutor(args.workers) as pool:
        while True:
            tasks=[]
            for f in sorted((ARM/'generated').glob('*.json.gz')):
                out=ARM/'static'/f.name
                if not out.exists():
                    tasks.append(f)
                else:
                    row=read(out)
                    if retry_static(row) or row['generation']!=read(f)['status']:
                        tasks.append(f)
            if tasks:
                print('queued',len(tasks),flush=True)
                list(pool.map(classify,tasks,chunksize=1))
            if not args.watch or (not tasks and (ARM/'generation-finished.json').exists()):
                break
            if not tasks:time.sleep(5)
