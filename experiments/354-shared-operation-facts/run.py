"""Recompile frozen profiles with the default CLI. No network or evaluation labels in scan inputs."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from collections import Counter
import argparse
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
sys.path.insert(0,str(EX/'352-transfer-rule-scope'))
from review import cli, panel, canonical, digest, read, write
from evaluate_full import key, verified
from scanner.authorization.rule import classify

BACKD = 'formal-c4-backd--1'
GYM = 'deployment-773e4885d4024c5c--1'


def single(folder, profile, family, cache):
    output = folder/family
    binary = cli.ROOT/profile['compiler']['path']
    compiler = folder/'compiler.cjs' if (folder/'compiler.cjs').exists() else binary.parent
    if not (output/'report.json').exists():
        proc = subprocess.run([sys.executable,'-m','scanner','scan',str(folder/'source'),'--config',str(folder/'config.json'),
                        '--solc-js',str(compiler),'--detectors',family,'--cache',str(cache),'--output',str(output)],
                       cwd=cli.ROOT/'Scanner',capture_output=True,text=True)
        if proc.returncode not in (0,2) or not (output/'report.json').is_file():
            raise RuntimeError(proc.stderr[-1200:])
    return read(output/'authorization-graphs.json'), read(output/'report.json')


def targets(run):
    out = []
    for row in run['entries']:
        if row['entry']['host'] != 'AmmGauge':
            continue
        for fact in row.get('source_facts',[]):
            if fact['at'] and fact['at'][0].endswith('/AmmGauge.sol') and fact['at'][1] in (156,159):
                decisions = [d for d in row['decisions'] if d['site']==fact['at']]
                out.append(dict(entry=row['entry']['signature'],fact=fact,decisions=decisions,
                                semantics=[s for s in row['semantic_sites'] if s['at']==fact['at']]))
    return out


def compare_singles(work, joint, profile, lock):
    result = {}
    for family in lock['detectors']:
        run,report = single(work/BACKD,profile,family,work/'cache')
        assert report['implementation_sha256']==joint['implementation']
        assert report['compiled']==joint['compiled'] and report['config_sha256']==joint['config']
        assert not report['diagnostics'] and report['detectors'][family]['issues']==joint['stages'][family]['issues']
        def project(rows):
            return [(r['entry'],r.get('source_context'),r.get('source_facts'),r.get('source_variants'),[d for d in r['decisions'] if d['family']==family]) for r in rows]
        assert project(run['entries'])==project(joint['entries']), family
        joint_answers = [t['semantics'] for t in targets(joint)]
        assert [t['semantics'] for t in targets(run)]==joint_answers
        result[family] = dict(entries=len(run['entries']),target_sites=len(targets(run)),
                              alerts=report['detectors'][family]['risk_decisions'],
                              facts_sha256=digest(canonical([r.get('source_facts') for r in run['entries']])))
    return result


def replay(work):
    lock=read(HERE/'manifest.json')
    base=EX/lock['baseline']
    assert digest((base/'artifacts.json').read_bytes())==lock['baseline_sha256']
    for name in ('cohort','source_profiles'):
        assert digest((cli.ROOT/lock[name]).read_bytes())==lock[name+'_sha256']
    profiles=cli.profile_table()
    implementation=cli.implementation()
    if 'implementation_sha256' in lock:
        assert implementation==lock['implementation_sha256']
    assert digest((cli.ROOT/'Scanner/scanner/authorization/rule.py').read_bytes())==lock['graph_rule_sha256']
    assert digest((cli.ROOT/'Scanner/scanner/authorization/decider.py').read_bytes())==lock['prompt_source_sha256']
    work=work.resolve()/implementation
    work.mkdir(parents=True,exist_ok=True)
    panel.receipt_cache(work/'cache')
    def scan(name):
        profile=profiles[name.rsplit('--',1)[0],1]
        assert digest(canonical(profile))==lock['profiles'][name]
        folder=work/name
        folder.mkdir(exist_ok=True)
        if (folder/'out/report.json').exists():
            run,missing=cli.pack(folder/'out'),read(folder/'packets.json')
        else:
            run,missing=cli.compile_profile(name,profile,work/'cache',folder)
        cli.baseline.validate_profile(run,profile,dict(implementation_sha256=implementation))
        assert not missing, (name,missing)
        print(name,len(run['items']),flush=True)
        return name,run
    with ThreadPoolExecutor(max_workers=3) as pool:
        runs=dict(pool.map(scan,lock['profiles']))
    before=verified(base,'runs.json.gz')
    roots=verified(base,'results.json')['current_gt']
    before[GYM]=verified(cli.HERE,'runs.json.gz')[GYM]
    roots['13']=[w for w in verified(cli.HERE,'results.json')['roots']['13']['witnesses'] if w['profile']==GYM]
    retained={}
    totals={}
    for name,run in runs.items():
        prior=before[name]
        assert run['diagnostics']==prior['diagnostics'] and run['compiled']==prior['compiled'],name
        assert run['stages']==prior['stages'],name
        def alerts(bundle):
            return Counter((canonical(bundle['entries'][i]['entry']),key(bundle['entries'][i]['decisions'][j]))
                           for i,j in bundle['items'])
        old,new=alerts(prior),alerts(run)
        def change(delta):
            return [dict(entry=json.loads(entry),family=k[0],kind=k[1],site=list(k[3]),count=count)
                    for (entry,k),count in delta.items()]
        totals[name]=dict(before=old.total(),after=new.total(),removed=change(old-new),added=change(new-old))
    for root,witnesses in roots.items():
        confirmed=[]
        for w in witnesses:
            name,i,j=w['profile'],w['entry'],w['decision']
            old=before[name]['entries'][i]
            for ni,nj in runs[name]['items']:
                row=runs[name]['entries'][ni]
                if row['entry']!=old['entry']: continue
                d=row['decisions'][nj]
                if key(d)==key(old['decisions'][j]) and classify(d['graph'])==dict(feasible=True,risk=[True]):
                    confirmed.append(dict(profile=name,entry=row['entry'],site=d['site'],kind=d['kind'],operands=d['operands']))
                    break
        assert confirmed,root
        retained[root]=confirmed
    joint=runs[BACKD]
    singles=compare_singles(work,joint,profiles['formal-c4-backd',1],lock)
    sites=targets(joint)
    assert len(sites)==10
    for t in sites:
        line=t['fact']['at'][1]
        if line==156:
            assert t['fact']['settlement']['role']=='accrual' and len(t['decisions'])==1
            d,=t['decisions']
            assert d['kind']=='ledger credit' and d['feasible'] and d['risk']==[False]
            assert 'settled existing account entitlement' in d['basis_sources']
            assert t['semantics'][0]['choice']=='yes' and t['semantics'][0]['status']=='cache'
        else:
            assert line==159 and t['fact']['settlement']['role']=='checkpoint' and not t['decisions']
    return dict(implementation_sha256=implementation,profiles=totals,singles=singles,targets=sites,gt=retained)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('work',type=Path)
    parser.add_argument('--freeze',action='store_true')
    args=parser.parse_args()
    result=replay(args.work)
    if args.freeze: write(HERE/'results.json',result)
    else: assert read(HERE/'results.json')==result
