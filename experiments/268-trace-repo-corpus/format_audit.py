"""Measure loss at the literal JSON fence check, using only stored provider outputs."""
import collections
import json
from pathlib import Path
import re
import sys
from evaluation import ARM,HERE,PLAN,ROOT,read

sys.path.insert(0,'/private/tmp/trace179-upstream/src')
from sens_func_extract4dapp import EIP_funcs,extract_functions,normalize_string

def audit():
    status=collections.Counter()
    by_source={}
    for file in sorted((ARM/'files').glob('*.json.gz')):
        r=read(file)
        if r['status']!='identification_failed' or r.get('error')!='no JSON fence':
            status[r['status']]+=1
            continue
        k=r['request']
        result=read(ARM/'receipts'/k[:2]/(k+'.json.gz'))['response']
        text=''.join(p['text'] for m in result['output'] if m['type']=='message' for p in m['content'] if p['type']=='output_text')
        try:names=[f['name'] for f in json.loads(text)['functions']]
        except (ValueError,TypeError,KeyError):
            status['other_unparsed']+=1
            continue
        s=PLAN['sources'][r['id']]
        code=(ROOT/s['path']).read_text()
        names_after=[]
        for name, snippet in extract_functions(names,code).items():
            if not snippet or normalize_string(name) in EIP_funcs:continue
            start=code.count('\n',0,code.index(snippet))+1
            end=start+snippet.count('\n')
            if any(start<=b['end_line'] and end>=b['start_line'] for b in (s['target_scope'] or {}).get('dependency_only_sections',[])):continue
            names_after.append(name)
        by_source[r['id']]=dict(request=k,selected=len(names),eligible=len(names_after))
        status['valid_bare_json']+=1
    return dict(counts=status,bare_selected=sum(i['selected'] for i in by_source.values()),
                bare_eligible=sum(i['eligible'] for i in by_source.values()),files=by_source)

if __name__=='__main__':
    data=audit()
    print(json.dumps({k:v for k,v in data.items() if k!='files'}))
    if '--freeze' in sys.argv:
        (ARM/'format-audit.json').write_text(json.dumps(data,indent=2)+'\n')
