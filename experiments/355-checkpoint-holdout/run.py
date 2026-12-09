"""Run the released Scanner, then ablate only settlement binding on the same compiled IR."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
EX=HERE.parent
sys.path.insert(0,str(EX/'352-transfer-rule-scope'))
from review import cli, panel, canonical, digest, read, write
sys.path.insert(0,str(EX/'324-scanner-authorization-graph'))
from run_scope import materialize
from scanner.__main__ import main
from scanner.authorization import pipeline


def inspect_target(data,site):
    result=[]
    for row in data['rows']:
        ir=row.get('ir',{})
        effects=[e for e in ir.get('effects',[]) if e['k']!='event']
        for i,w in enumerate(effects):
            if w['at']!=site or 'slot' not in w:
                continue
            prev=effects[i-1] if i else {}
            obs=row.get('references',{})
            terms=obs.get('terms',[])
            stores=[s for s in obs.get('stores',[]) if s['f']==w['f'] and s['at']==site]
            result.append(dict(entry=row['entry'],effect=w['i'],field=w['slot']['id'],slot_name=w['slot']['name'],ledger=w.get('ledger'),
                difference_field=str(w['slot']['id']) in data.get('differenceFields',{}),
                previous=dict(site=prev.get('at'),kind=prev.get('k'),op=prev.get('op'),
                              frame=prev.get('f'),same_guards=prev.get('c')==w['c']),
                op=w['op'],frame=w['f'],complete_ir=not ir['limits']['truncated'],
                terms=[dict(cell=terms[s['ref']][0],value=terms[s['value']][0] if s['value'] else None) for s in stores]))
    return result


def summarize(graphs,stages,target,baseline):
    entries=graphs['entries']
    rows=stages['E3']['rows']
    items={(r['graph_entry'],r['graph_decision']) for r in rows}
    observed=[]
    for i,row in enumerate(entries):
        for fact in row.get('source_facts',[]):
            if fact['at']!=target['site'] or 'storage' not in fact: continue
            ds=[dict(kind=d['kind'],family=d['family'],operands=d['operands'],feasible=d['feasible'],
                     risk=d['risk'],emitted=(i,j) in items,bases=d['basis_sources'])
                for j,d in enumerate(row['decisions']) if d['effect']==fact['effect'] and d['site']==fact['at']]
            observed.append(dict(entry=row['entry'],fact=fact,decisions=ds,
                                 semantics=[s for s in row['semantic_sites'] if s['at']==fact['at']]))
    hits={}
    for b in baseline:
        exact=[d for r in observed if r['entry']==b['entry'] for d in r['decisions']
               if (d['family'],d['kind'],d['operands'])==(b['family'],b['kind'],b['operands']) and d['emitted']]
        hits[b['alert_id']]=len(exact)
    return dict(target_matches=hits,target_facts=observed,
                target_e3_alerts=sum(d['emitted'] for r in observed for d in r['decisions']),
                checkpoint_facts=sum(r['fact'].get('settlement',{}).get('role')=='checkpoint' for r in observed),
                by_family={k:len(s['rows']) for k,s in stages.items()},
                issues={k:s['issues'] for k,s in stages.items() if s['issues']},
                receipts=dict(Counter(r['status'] for r in graphs['semantic_requests'])))


def run_project(name,target,baseline,cache,work,lock):
    profile=cli.profile_table()[name.rsplit('--',1)[0],1]
    assert digest(canonical(profile))==target['profile_sha256']
    src,compiler=materialize(name.rsplit('--',1)[0],work,cache)
    assert digest((src/target['site'][0]).read_bytes())==target['source_sha256']
    evaluate=pipeline.evaluate
    evidence={}
    def measured(folder,groups,*args,**kwargs):
        digests=[digest((folder/g).read_bytes()) for g in groups]
        evidence['ir_sha256']=digests
        evidence['site_ir']=[v for g in groups for v in inspect_target(read(folder/g),target['site'])]
        on,stages=evaluate(folder,groups,*args,**kwargs)
        evidence['enabled']=summarize(on,stages,target,baseline)
        with patch.object(pipeline,'bind_settlements',lambda model,fields: None):
            off,off_stages=evaluate(folder,groups,*args,**kwargs)
        evidence['disabled']=summarize(off,off_stages,target,baseline)
        assert digests==[digest((folder/g).read_bytes()) for g in groups]
        return on,stages
    out=work/'out'
    argv=['scanner','scan',str(src),'--config',str(work/'config.json'),'--solc-js',str(compiler),
          '--detectors',','.join(lock['detectors']),'--cache',str(cache),'--output',str(out)]
    with patch.object(pipeline,'evaluate',measured), patch.object(sys,'argv',argv):
        status=main()
    assert status in (0,2) and (out/'report.json').is_file()
    normal=cli.pack(out)
    cli.baseline.validate_profile(normal,profile,lock)
    evidence['diagnostics']=normal['diagnostics']
    evidence['compiled_target']=target['site'][0] in normal['compiled']
    assert evidence['compiled_target'] and evidence['enabled']['by_family']['E3']==sum(
        normal['entries'][i]['decisions'][j]['family']=='E3' for i,j in normal['items'])
    for variant in ('disabled','enabled'):
        data=evidence[variant]
        assert set(data['receipts'])<={'cache'} and all(any(
            r['entry']==b['entry'] for r in data['target_facts']) for b in baseline)
    return evidence


def run(work):
    lock=read(HERE/'manifest.json')
    assert cli.implementation()==lock['implementation_sha256']
    for f,k in [(cli.HERE/'alerts.jsonl.gz','baseline_alerts_sha256'),(EX/'354-shared-operation-facts/manifest.json','development_manifest_sha256'),
                (cli.ROOT/lock['cohort'],'cohort_sha256'),(cli.ROOT/lock['source_profiles'],'source_profiles_sha256')]:
        assert digest(f.read_bytes())==lock[k]
    with gzip.open(cli.HERE/'alerts.jsonl.gz') as stream:
        alerts={a['alert_id']:a for a in map(json.loads,stream)}
    cache=work/'cache'
    panel.receipt_cache(cache)
    runs={}
    for name,target in lock['targets'].items():
        folder=work/name; folder.mkdir()
        baseline=[alerts[k] for k in target['historical_alerts']]
        runs[name]=run_project(name,target,baseline,cache,folder,lock)
    return runs


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--freeze',action='store_true')
    args=parser.parse_args()
    with TemporaryDirectory(prefix='scanner355-') as tmp:
        results=run(Path(tmp))
    if args.freeze: write(HERE/'results.json',results)
    else: assert results==read(HERE/'results.json')
