"""Run each selected full source configuration through the offline default graph CLI."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from freeze import HERE, cli, canonical, digest, identity, read, write
from review import panel
from scanner.authorization.rule import classify

def run(work):
    lock = read(HERE/'manifest.json')
    choice = read(HERE/'selection.json')
    before = read(HERE/'baseline.json')
    for path,sha in lock['inputs'].items():
        assert digest((cli.ROOT/path).read_bytes())==sha,path
    impl = cli.implementation()
    assert impl==lock.get('implementation_sha256',impl)
    work=work.resolve()/impl
    work.mkdir(parents=True,exist_ok=True)
    cache=work/'cache'
    panel.receipt_cache(cache)
    profiles=cli.profile_table()
    def scan(name):
        slug,index=name.rsplit('--',1)
        p=profiles[slug,int(index)]
        assert digest(canonical(p))==lock['profiles'][name]
        target=work/name
        target.mkdir(exist_ok=True)
        if (target/'out/report.json').exists():
            data,missing=cli.pack(target/'out'),read(target/'packets.json')
        else:
            data,missing=cli.compile_profile(name,p,cache,target)
        cli.baseline.validate_profile(data,p,dict(implementation_sha256=impl))
        assert all(data[k]==before[name][k] for k in ('sources','config','compiled'))
        assert not missing and all(r['status']=='cache' for r in data['semantic_requests']),name
        ds=[d for row in data['entries'] for d in row['decisions']]
        assert all(d['influence']['inputs'] and d['influence']['field'] and d['influence']['site'] for d in ds)
        alerts = [(identity(data['entries'][i]['entry'],d),d) for i,j in data['items']
                  for d in [data['entries'][i]['decisions'][j]]]
        target=choice['targets'].get(name)
        evidence={}
        if target:
            entry,=[r for r in data['entries'] if r['entry']==target['entry']]
            evidence=dict(target_count=sum(a==target for a,d in alerts),
                target_built=sum(identity(entry['entry'],d)==target for d in entry['decisions']),
                same_effect=[dict(identity=a,influence=d['influence']) for a,d in alerts
                             if a['entry']==target['entry'] and a['site']==target['site'] and a['effect']==target['effect']],
                fact=next(f for f in entry['source_facts'] if f['effect']==target['effect']))
        roots={}
        for root,witnesses in choice['roots'].items():
            for w in witnesses:
                if w['profile']!=name: continue
                for a,d in alerts:
                    if all(a[k]==w[k] for k in ('entry','effect','site','family')):
                        exact = a=={k:v for k,v in w.items() if k!='profile'}
                        source=(root in ('4','8','95','166') and w['kind']=='destination' and w['operands']['object']=='S'
                            and a['kind']=='payment source' and a['operands']['object']==w['operands']['scope'][1]
                            and a['operands']['scope']==[w['operands']['scope'][0],'S'])
                        if (exact or source) and classify(d['graph'])=={'feasible':True,'risk':[True]}:
                            roots.setdefault(root,[]).append(dict(identity=a,match='exact' if exact else 'source',
                                                                 influence=d['influence'],graph=d['graph']))
        a0=Counter(canonical(a) for a in before[name]['alerts'])
        a1=Counter(canonical(a) for a,d in alerts)
        import json
        result=dict(before=a0.total(),after=a1.total(),removed=[json.loads(k) for k in (a0-a1).elements()],
            added=[json.loads(k) for k in (a1-a0).elements()],decisions=len(ds),receipts=len(data['semantic_requests']),
            diagnostics=data['diagnostics'],stages=data['stages'],roots=roots,**evidence)
        print(name,result['before'],result['after'],'target',result.get('target_count'),list(roots),flush=True)
        return name,result
    with ThreadPoolExecutor(max_workers=3) as pool:
        results=dict(pool.map(scan,sorted(lock['profiles'])))
    return dict(implementation_sha256=impl,projects=results)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work',type=Path)
    p.add_argument('--rebuild',action='store_true')
    args=p.parse_args()
    with TemporaryDirectory() as tmp:
        data=run(args.work or Path(tmp))
    if args.rebuild:
        write(HERE/'results.json',data)
    else:
        assert data==read(HERE/'results.json')
