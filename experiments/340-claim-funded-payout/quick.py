"""Replay the selected hosts' typed IR and solve their payout decisions without recompiling."""
import argparse
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from run import HERE, PANEL, canonical, digest, read, profile_table, atomic
from scanner.authorization.claim_payout import bind
from scanner.authorization.extract import Extractor
from scanner.authorization.rule import classify
from scanner.source import read_project

ROOT=HERE.parent.parent
HOSTS=dict(zip(PANEL,('StakingRewardsV2','StaxLPStaking'),strict=True))
CACHE=HERE/'quick-ir.json.gz'
EXPECTED=HERE/'panel-expected.json'


def cli_decisions(rows, host):
    return [[row['entry'], d['effect'], dict(feasible=d['feasible'],risk=d['risk']), d.get('claim_evidence')]
            for row in rows if row['entry']['host']==host for d in row['decisions']
            if d['kind']=='destination' and d['operands']['scope'][-1]=='S']


def frontend_key():
    src=ROOT/'Scanner'
    files=[*sorted((src/'scanner').rglob('*.cjs')),src/'package-lock.json']
    return digest(canonical({str(p.relative_to(src)):digest(p.read_bytes()) for p in files}))


def rebuild():
    sys.path.insert(0,str(HERE.parent/'324-scanner-authorization-graph'))
    from run_scope import materialize
    groups={}
    for name,host in HOSTS.items():
        job,n=name.rsplit('--',1)
        assert n=='1'  # materialize uses the registered first compiler profile.
        with TemporaryDirectory() as td:
            folder=Path(td)
            src,compiler=materialize(job,folder,folder/'cache')
            _,files,settings,_=read_project(src,folder/'config.json')
            data=dict(files=files,settings=settings,compiler=str(compiler),host=host)
            raw=subprocess.check_output(['node','-e',"""
const fs=require('fs'), spec=JSON.parse(fs.readFileSync(0));
const {compile}=require('./scanner/compiler.cjs'), {build}=require('./scanner/authorization/frontend.cjs');
const ctx=compile(spec.files,spec.settings,require(spec.compiler),true);
if(ctx.errors) throw Error(ctx.errors);
const data=build(ctx,true,['C1','C2','E1','E2','E3']);
const rows=data.rows.filter(r=>r.entry.host===spec.host).map(({entry,ir,references})=>({entry,ir,references}));
process.stdout.write(JSON.stringify({compiler:data.compilerVersion,state:data.state,rows}));
"""],input=json.dumps(data).encode(),cwd=ROOT/'Scanner')
            groups[name]=json.loads(raw)
            assert groups[name]['rows'] and all(row.get('ir') for row in groups[name]['rows'])
    atomic(CACHE,gzip.compress(canonical(dict(frontend=frontend_key(),groups=groups)),mtime=0))


def replay(compare):
    cache=read(CACHE)
    assert cache['frontend']==frontend_key(),'Rebuild the typed panel after frontend changes'
    expected=read(EXPECTED)
    assert expected.keys()==cache['groups'].keys()
    count=0
    for name,group in cache['groups'].items():
        models=[]
        for r in group['rows']:
            m=Extractor(r['ir'],r['entry'],group['state'],{}, {},None)
            m.references=r.get('references',{})
            m.compiler_version=group['compiler']
            models.append(m)
        if all(not m.ir['limits']['truncated'] and m.root_end is not None for m in models):
            bind(models)
        decisions=[]
        for m in models:
            for _,kind,e,g in m.facts({'E2'}):
                if kind=='destination' and g.operands['scope'][-1]=='S':
                    decisions.append([m.entry,e['i'],classify(g.export()),m.claim_payouts.get(e['i'])])
        if decisions!=expected[name]:
            for i,(old,new) in enumerate(zip(expected[name],decisions)):
                if old!=new:
                    raise AssertionError(f"{name} decision {i} ({old[0]['signature']}) expected {old[2:]}, got {new[2:]}")
            raise AssertionError(f"{name}: expected {len(expected[name])} decisions, got {len(decisions)}")
        if compare:
            actual=read(compare/name/'authorization-graphs.json')['entries']
            assert decisions==cli_decisions(actual,HOSTS[name]),name
        print(name, 'decisions',len(decisions),'risky',sum(any(a['risk']) for _,_,a,_ in decisions),
              'with funding proof',sum(p is not None for *_,p in decisions))
        count+=len(decisions)
    return count


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--rebuild',action='store_true',help='recompile and replace the two-host IR file')
    ap.add_argument('--compare',type=Path,help='verify against the normal CLI output directory')
    args=ap.parse_args()
    if args.rebuild:
        rebuild()
    start=perf_counter()
    print('decisions solved',replay(args.compare),'seconds',round(perf_counter()-start,3))
