"""Recompile the fixed project panel and re-solve original GT decisions."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
EX = HERE.parent
sys.path.insert(0,str(EX/'352-transfer-rule-scope'))
from review import cli, panel, read, write, canonical, digest
from evaluate_full import verified
from scanner.authorization.rule import classify

PREVIOUS = EX/'354-shared-operation-facts'
SELECTION = read(HERE/'selection.json')
TARGETS = SELECTION['development'] | SELECTION['holdout']


def identity(row, decision):
    return {'entry': row['entry'], **{k:decision[k] for k in ('family','kind','site','effect','operands')}}


def project(run, target):
    alerts = [identity(run['entries'][i],run['entries'][i]['decisions'][j]) for i,j in run['items']]
    filename,*lines = target
    def selected(site):
        return site and Path(site[0]).name==filename and site[1] in lines
    facts = []
    for row in run['entries']:
        for fact in row.get('source_facts',[]):
            if selected(fact['at']) and 'storage' in fact:
                facts.append(dict(entry=row['entry'],effect=fact['effect'],at=fact['at'],
                                  settlement=fact.get('settlement')))
    return dict(implementation=run['implementation'],config=run['config'],compiled=run['compiled'],
                sources=run['sources'],diagnostics=run['diagnostics'],issues=run['stages'],
                alerts=alerts,targets=[a for a in alerts if selected(a['site'])],facts=facts,
                receipts=dict(Counter(r['status'] for r in run['semantic_requests'])))


def gt_panel():
    previous=verified(PREVIOUS,'results.json')['gt']
    roots=verified(cli.HERE,'results.json')['roots']
    old=verified(cli.HERE,'runs.json.gz')
    panel={}
    for root,r in roots.items():
        if not r['matched']:
            continue
        witnesses=[]
        for w in r['witnesses']:
            row=old[w['profile']]['entries'][w['entry']]
            witnesses.append(dict(profile=w['profile'],**identity(row,row['decisions'][w['decision']])))
        panel[root]=witnesses
    return previous,panel


def inputs():
    panel15,panel10=gt_panel()
    names=set(TARGETS) | set(read(PREVIOUS/'manifest.json')['profiles'])
    names.update(w['profile'] for rows in panel10.values() for w in rows)
    return sorted(names),panel15,panel10


def delta(before, after):
    old = Counter(canonical(a) for a in before)
    new = Counter(canonical(a) for a in after)
    return dict(before=len(before),after=len(after),removed=[json.loads(k) for k in (old-new).elements()],
                added=[json.loads(k) for k in (new-old).elements()])


def run(work):
    manifest=read(HERE/'manifest.json')
    impl=cli.implementation()
    assert impl==manifest['implementation_sha256']
    for path,sha in manifest['locks'].items():
        assert digest((cli.ROOT/path).read_bytes())==sha,path
    names,panel15,panel10=inputs()
    work=work.resolve()/impl
    work.mkdir(parents=True,exist_ok=True)
    cache=work/'cache'
    panel.receipt_cache(cache)
    profiles=cli.profile_table()
    def scan(name):
        slug,index=name.rsplit('--',1)
        p=profiles[slug,int(index)]
        assert digest(canonical(p))==manifest['profiles'][name]
        out=work/name
        out.mkdir(exist_ok=True)
        if (out/'out/report.json').is_file():
            data=cli.pack(out/'out')
            missing=read(out/'packets.json')
        else:
            data,missing=cli.compile_profile(name,p,cache,out)
        cli.baseline.validate_profile(data,p,dict(implementation_sha256=impl))
        assert not missing and all(r['status']=='cache' for r in data['semantic_requests']),name
        emitted=[(identity(data['entries'][i],data['entries'][i]['decisions'][j]),
                  data['entries'][i]['decisions'][j]['graph']) for i,j in data['items']]
        return name,(project(data,TARGETS[name]) if name in TARGETS else None,emitted)
    old=read(HERE/'baseline.json')
    with ThreadPoolExecutor(max_workers=3) as pool:
        runs=dict(pool.map(scan,names))
    result={}
    for name in TARGETS:
        new=runs[name][0]
        for key in ('sources','compiled','config','diagnostics'):
            assert new[key]==old[name][key],(name,key)
        result[name]=dict(total=delta(old[name]['alerts'],new['alerts']),
                          target=delta(old[name]['targets'],new['targets']),
                          receipts=new['receipts'],issues=new['issues'],facts=new['facts'])
    def score(roots):
        hits={}
        for root,references in roots.items():
            evidence=[]
            for w in references:
                for current,graph in runs[w['profile']][1]:
                    if all(current[k]==v for k,v in w.items() if k!='profile'):
                        if classify(graph)==dict(feasible=True,risk=[True]):
                            item=dict(profile=w['profile'],**current)
                            if item not in evidence: evidence.append(item)
            hits[root]=evidence
        return hits
    return dict(projects=result,gt_dev15=score(panel15),gt_dev10=score(panel10),
                compiled_profiles=len(runs),implementation_sha256=impl)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work',type=Path)
    parser.add_argument('--freeze',action='store_true')
    args=parser.parse_args()
    with TemporaryDirectory() as tmp:
        result=run(args.work or Path(tmp))
    if args.freeze: write(HERE/'results.json',result)
    else: assert result==read(HERE/'results.json')
