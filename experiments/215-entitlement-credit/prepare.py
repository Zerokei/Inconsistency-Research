"""Build the offline census or freeze source-only packets for the six development projects."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXP = HERE.parent
sys.path.insert(0, str(ROOT / 'misc/dataset-workbench'))
from source_target_scope import require_scope_coverage

REGISTRY = EXP / '208-public-substep-scan/registry-247.json.gz'
OLD = EXP / '183-business-config-corpus/units.json'
TARGETS = {27, 46, 51, 65, 91, 99}
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def encoded(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2)+'\n').encode()


def freeze(name, data):
    path = HERE/name
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f'Frozen file differs: {name}')
    else:
        path.write_bytes(data)


def inventory():
    raw = gzip.decompress(REGISTRY.read_bytes())
    assert sha(raw) == 'aeb5eb2b254f69ffa657e7107c8d1bc12f7ecca00e0b2852a9334e919a17dcb0'
    units = json.loads(OLD.read_bytes())
    records = {}
    cases = {}
    for row in json.loads(raw)['cases']:
        if not row['directory'].startswith('datasets/test_cases/'):
            continue
        cases[row['case_id']] = row
        for f in row['source_files']:
            if f.get('source_provenance') == 'public-reproduction' or 'public-reproduction' in f.get('source_flags',[]):
                continue
            records[f['path']] = f
    for p, f in records.items():
        if any(p in u['aliases'] for u in units):
            continue
        assert p.endswith('/UniSwapRouter.sol')
        project = next(u['project'] for u in units if Path(p).parent == Path(u['path']).parent)
        units.append(dict(project=project,sha=f['sha256'],path=p,aliases=[p],version='0.5.16',
                          production=[],target_scope=f['target_scope']))
    assert set(records) == {p for u in units for p in u['aliases']}
    for u in units:
        for p in u['aliases']:
            data=(ROOT/p).read_bytes()
            assert sha(data)==u['sha']==records[p]['sha256']
            assert u['target_scope']==records[p].get('target_scope')
            require_scope_coverage(data,u['target_scope'])
    return units,cases


def analyze(args):
    unit, contexts = args
    result = subprocess.run(['node',str(HERE/'detector.cjs')],input=encoded(dict(units=[unit],contexts=contexts)),
                            stdout=subprocess.PIPE,check=True)
    return json.loads(result.stdout)[0]


def build(mode):
    units,cases=inventory()
    samples=json.loads((EXP/'178-dualsvd-ac-rule/manifest.json').read_bytes())['samples']
    wanted={s['id']:s for s in samples if s['id'] in TARGETS}
    projects={u['project'] for u in units if any(s['source'] in u['aliases'] for s in wanted.values())}
    if mode=='dev':
        units=[u for u in units if u['project'] in projects]
        case=cases[wanted[51]['finding'].split('/')[0]]
        fixed=next(f for f in case['fixed_source_files'] if f['path'].endswith('UERII.sol'))
        for project,p,hosts,digest in [('control-issuance',fixed['path'],['UERII'],fixed['sha256']),
                ('control-allocation',str((HERE/'controls.sol').relative_to(ROOT)),['CommunityClaim','SharePool'],None)]:
            units.append(dict(project=project,path=p,sha=digest or sha((ROOT/p).read_bytes()),production=hosts,
                              version='0.8.18',aliases=[p],target_scope=None))
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(analyze,[(u,mode=='dev') for u in units]))
    if mode=='census':
        counts=[{**{k:u[k] for k in ('project','path','aliases','sha','production','target_scope')},
                 'version':r['version'],'state':r['state'],'compilation_sources':r.get('compilation_sources',[]),'public_entries':r['entries'],
                 'candidates':len(r['candidates'])} for u,r in zip(units,results,strict=True)]
        freeze('census.json',encoded(counts))
        print(len(cases),'cases',len(counts),'units',Counter(r['state'] for r in counts),
              sum(r['public_entries'] for r in counts),'entries',sum(r['candidates'] for r in counts),'candidates')
        return
    packets,cohort={},{}
    docs={k:v for row in results for k,v in row.get('fragments',{}).items()}
    sources=[]
    for u,r in zip(units,results,strict=True):
        sources.append({**u,'state':r['state'],'compilation_sources':r.get('compilation_sources',[]),'entries':r['entries'],'candidates':len(r['candidates'])})
        for e in r['candidates']:
            host,signature=e['host'],e['signature']
            # Only the designated issuance function is a control in the successor contract.
            if u['project']=='control-issuance' and signature!='mint(address,uint256)':
                continue
            key=sha(encoded([u['sha'],host,signature,e['line']]))
            refs=list(e['docs'])
            possible=[]
            for effect in e['effects']:
                if effect['kind'] not in ('share_deposit','external_issuance'):
                    continue
                for other,res in zip(units,results,strict=True):
                    if other['project']!=u['project'] or Path(other['path']).parent!=Path(u['path']).parent:
                        continue
                    for impl in res.get('implementations',{}).get(effect['signature'],[]):
                        if effect.get('receiver_type','').startswith('contract ') and any(
                                c==effect['receiver_type'][9:] for c in other['production']) and impl['host']!=effect['receiver_type'][9:]:
                            continue
                        possible.append(dict(at=effect['line'],host=impl['host'],documents=impl['docs']))
                        refs.extend(impl['docs'])
            # Bound model context deterministically. Explicit gaps prevent unsupported certainty.
            selected={}
            remaining=32000
            for ref in dict.fromkeys(refs):
                d=docs[ref]
                if len(d['code'])<=remaining:
                    selected[ref]=d
                    remaining-=len(d['code'])
            packets[key]=dict(host=host,entry=signature,entry_document=e['docs'][0],effects=e['effects'],
                              calls=e['links'],compatible_implementations=possible,documents=selected,
                              omitted_documents=[ref for ref in dict.fromkeys(refs) if ref not in selected])
            cohort[key]=dict(source=u['sha'],project=u['project'],path=u['path'],host=host,signature=signature,line=e['line'])
    freeze('dev-sources.json',encoded(sources))
    freeze('cohort.json',encoded(cohort))
    freeze('inputs.json.gz',gzip.compress(encoded(packets),mtime=0))
    print(len(cohort),'candidate entries',Counter(c['project'] for c in cohort.values()))
    for n,s in wanted.items():
        print(n,[r['signature'] for r in cohort.values() if r['source']==s['sha256'] and r['signature'].split('(')[0] in s['entries']])

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['dev','census'])
    build(parser.parse_args().mode)
