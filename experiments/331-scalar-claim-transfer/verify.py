"""Verify original and fixed outcomes, arithmetic certificates and legal controls."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
from study import HERE,ROOT,EX,JOBS
from controls import run_controls
from fixed import fixed_control,equality_ablation
from scanner.authorization.rule import classify


def read(p):
    return json.loads(p.read_bytes())


def validate_answer(row):
    assert classify(row['graph'])=={'feasible':row['feasible'],'risk':row['risk']}


def audit_group(group):
    assert group['entries']==group['analyzed']+len(group['skipped'])
    for use in group['withdrawal_uses']:
        assert use['entry']['bytecode'] and use['guard_sites'] and use['feasible'] and use['risk']==[False]
        validate_answer(use)
    for row in group['movements']:
        for a in [row['main'],row['no_new_funds'],row['holder'],row['prior_surplus'],
                  *row['caller_funded'],*row['funded_no_debit']]:
            validate_answer(a)
        n=row['numeric']
        if n:
            answers=subprocess.run(['z3','-in'],input=n['script'],text=True,capture_output=True,
                                   check=True,timeout=15).stdout.splitlines()
            assert answers==n['answers'] and answers[2]=='unsat'


def score(runs,fixed,controls):
    prior=read(EX/'330-custody-asset-choice/results.json')
    statuses=prior['experiment_root_status'].copy()
    cohort=read(ROOT/'datasets/cohorts/overgrant-r412-v2.json')
    assert (cohort['registry_version'],cohort['cohort_revision'])==(412,2)
    assert len(statuses)==57 and statuses.keys()<=cohort['included'].keys() and set(runs)==set(JOBS)
    totals=Counter()
    withheld=[]
    for job,project in runs.items():
        for g in project['groups']:
            audit_group(g)
            assert g['without_roles']==dict(entries=g['entries'],movements=0)
            for k in ('entries','analyzed'):
                totals[k]+=g[k]
            totals['account_uses']+=len(g['withdrawal_uses'])
            totals['movements']+=len(g['movements'])
            if job!='formal-c4-maple':
                assert not g['movements']
                withheld.extend((job,u['entry']['signature']) for u in g['withdrawal_uses'])
    assert set(withheld)=={('formal-c4-pooltogether-july','withdrawReserve(address,uint104)'),
                           ('formal-c4-init-capital','borrow(address,uint256)')}
    group,=runs['formal-c4-maple']['groups']
    proofs={u['entry']['signature'].split('(')[0]:u for u in group['withdrawal_uses']}
    first,second=proofs['drawdownFunds'],proofs['claimFunds']
    assert first['guard_sites'][0][1]==66 and second['guard_sites'][0][1]==162
    assert (first['charge'][1],second['charge'][1])==(149,237)
    assert first['role']!=second['role'] and first['asset']==second['asset']
    for row in group['movements']:
        fn=row['entry']['signature']
        debit,credit,invoke={'closeLoan(uint256)':(140,142,58),'makePayment(uint256)':(163,165,88)}[fn]
        assert row['debit'][:2]==['contracts/MapleLoanInternals.sol',debit]
        assert row['credit'][:2]==['contracts/MapleLoanInternals.sol',credit]
        assert row['origin']==first['role'] and row['recipient']==second['role']
        assert row['scope']==[first['asset'],'R'+str(first['slot']),'R'+str(second['slot'])]
        pull,=row['pulls']
        assert (pull['payer'],pull['to'],pull['asset'],pull['amount'])==('U','S',first['asset'],'A0')
        assert pull['chain'][-1][:2]==['contracts/MapleLoan.sol',invoke]
        source=row['surplus_evidence']
        assert source['definition'][1:3]==[338,342] and {str(first['slot']),str(second['slot'])}<=set(source['states'])
        token_read,=source['reads']
        assert token_read['method']=='balanceOf(address)' and token_read['receiver']==first['asset'] and token_read['args']==['S']
        assert row['numeric']['answers']==['sat','sat','unsat','sat']
        assert row['bases']==['control of source claim','custodian receipt enters measured surplus']
        assert row['main']['feasible'] and row['main']['risk']==[True]
        assert row['no_new_funds']['feasible'] and row['no_new_funds']['risk']==[True]
        for a in [row['holder'],*row['caller_funded']]:
            assert a['feasible'] and a['risk']==[False]
        assert row['prior_surplus']['feasible'] and row['funded_no_debit'][0]['feasible']
    assert len(group['movements'])==2 and len({r['entry']['signature'] for r in group['movements']})==2
    audit_group(fixed)
    fixed_moves={r['entry']['signature']:r for r in fixed['movements']}
    assert set(fixed_moves)=={'closeLoan(uint256)','makePayment(uint256)'}
    assert all(r['main']['risk']==r['no_new_funds']['risk']==[True] for r in fixed_moves.values())
    diagnostics=equality_ablation(fixed)
    for fn,r in diagnostics.items():
        assert all(a['feasible'] for a in r['cases'].values())
        assert {k:a['risk'][0] for k,a in r['cases'].items()}=={
            'neither':True,'surplus':fn.startswith('makePayment'),'due':True,'both':False}
    expected={'authorized':True,'viaAliases':True,'assigned':True,'augmented':True,'funded':True,
              'replenished':False,'separatePaths':False,'authorizedWithCharge':True}
    for k,c in controls.items():
        audit_group(c)
        assert c['entries']==c['analyzed']==25
        rows={r['entry']['signature'].split('(')[0]:r for r in c['movements']}
        assert len(rows)==len(c['movements']) and rows.keys()==expected.keys()
        for fn,r in rows.items():
            assert r['entry']['host']=='Accounts' and r['main']['risk']==[False] and r['main']['feasible']==expected[fn]
            other=next(x for x in controls['original']['movements'] if x['entry']['signature']==r['entry']['signature'])
            assert r['main']['graph']==other['main']['graph']
        assert rows['assigned']['quantity']==rows['augmented']['quantity']=='A1*A0'
        assert rows['funded']['bases'][-1]=='received quantity enters source balance'
        assert rows['authorizedWithCharge']['pulls'] and not rows['authorizedWithCharge']['funded_no_debit']
        assert rows['authorizedWithCharge']['bases']==['control of source claim','explicit authority at movement']
        assert sum(u['entry']['host']=='SharedAccounts' for u in c['withdrawal_uses'])==1
    assert statuses['105']=='no_matching_witness'
    statuses['105']='experiment_source_bytecode'
    return dict(project_totals=totals,fixed_entries=fixed['entries'],fixed_fp_entries=len(fixed_moves),
                fixed_diagnostics=diagnostics,fixture_entries=sum(c['entries'] for c in controls.values()),
                fixture_risk_decisions=0,default_source_strict=prior['default_source_strict'],
                experiment_root_status=statuses,experiment_strata=Counter(statuses.values()))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--freeze',type=Path)
    args=ap.parse_args()
    if not args.freeze:
        for path,h in read(HERE/'manifest.json')['sha256'].items():
            assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==h,path
    compiled=args.freeze or HERE/'runs.json.gz'
    projects=json.loads(gzip.decompress(compiled.read_bytes()))
    fixed,controls=fixed_control(),run_controls()
    result=score(projects,fixed,controls)
    comparison=dict(fixed=fixed,controls=controls)
    if args.freeze:
        (HERE/'runs.json.gz').write_bytes(compiled.read_bytes())
        (HERE/'comparisons.json.gz').write_bytes(gzip.compress(json.dumps(comparison,sort_keys=True).encode(),mtime=0))
        (HERE/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    else:
        assert comparison==json.loads(gzip.decompress((HERE/'comparisons.json.gz').read_bytes()))
        assert result==read(HERE/'results.json')
    print(dict(result['project_totals']),result['fixed_fp_entries'],dict(result['experiment_strata']))
