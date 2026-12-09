"""Run the author's candidate prompts and extractor against complete neutral source files."""
import argparse
import ast
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from transport import ARM, PLAN, ROOT, call, init, packed, read

UP = Path('/private/tmp/trace179-upstream/src')
sys.path.insert(0,str(UP))
from sens_func_extract4dapp import EIP_funcs, extract_functions, normalize_string


def author_prompt(module):
    source=(UP/(module+'.py')).read_bytes()
    assert hashlib.sha256(source).hexdigest()==PLAN['upstream_sources'][module+'.py']
    tree=ast.parse(source)
    expressions=[n.value for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='prompt' for t in n.targets)]
    assert len(expressions)==1
    return compile(ast.Expression(expressions[0]),str(UP/(module+'.py')),'eval')


IDENTIFY=author_prompt('sens_func_identify')
COMPLETE=author_prompt('code_completion')
REFLECT=author_prompt('self_reflection')


def one(pair):
    ident,s=pair
    dest=ARM/'files'/(ident+'.json.gz')
    if dest.exists(): return
    raw=(ROOT/s['path']).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==s['sha256']
    code=(ROOT/s['path']).read_text()
    row=dict(id=ident,name=s['name'],status='complete',selected=[],candidates=[],excluded=[])
    if any(marker in s['name'].lower() for marker in ['interface','librar','util','mock','test']):
        row['status']='upstream_path_filter'
        packed(dest,row)
        return
    try:
        key, answer=call('SensFuncIdentify',eval(IDENTIFY,{'__builtins__':{}},{'code_content':code}))
        row['request']=key
        block=re.search(r'```json(.*?)```',answer,re.S)
        if not block: raise ValueError('no JSON fence')
        names=[f['name'] for f in json.loads(block[1])['functions']]
        row['selected']=names
        for name,snippet in extract_functions(names,code).items():
            if normalize_string(name) in EIP_funcs or snippet is None: continue
            if not re.fullmatch(r'[A-Za-z_$][\w$]*',name): raise ValueError('invalid identifier')
            start=code.index(snippet)
            line=code.count('\n',0,start)+1
            end=line+snippet.count('\n')
            spans=(s['target_scope'] or {}).get('dependency_only_sections',[])
            if any(line<=item['end_line'] and end>=item['start_line'] for item in spans):
                row['excluded'].append(dict(name=name,start=line,end=end,reason='dependency_overlap'))
                continue
            row['candidates'].append(dict(name=name,start=line,end=end,snippet=snippet))
    except (ValueError,KeyError,TypeError) as err:
        row['status']='identification_failed'
        row['error']=str(err)[:250]
    packed(dest,row)


def safe(pair):
    try:
        one(pair)
    except Exception as err:
        print(pair[0],type(err).__name__,str(err)[:150],flush=True)


if __name__=='__main__':
    cmd=argparse.ArgumentParser()
    cmd.add_argument('--workers',type=int,default=8)
    cmd.add_argument('--limit',type=int)
    cmd.add_argument('--pilot',action='store_true')
    a=cmd.parse_args()
    init()
    items=sorted(PLAN['sources'].items(), key=lambda item:item[1]['bytes'])
    if a.pilot:
        old=json.loads((ROOT/'experiments/266-trace-benchmark/manifest.json').read_text())
        ids={s['case'] for s in old['samples']}
        subset={f['id'] for c in PLAN['cases'] if c['case'] in ids for f in c['files']}
        items=[item for item in items if item[0] in subset]
    with ThreadPoolExecutor(a.workers) as pool: list(pool.map(safe,items[:a.limit]))
