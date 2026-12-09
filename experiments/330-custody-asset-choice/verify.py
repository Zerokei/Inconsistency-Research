"""Score after solving. Rebuild controls and re-solve all frozen graphs."""
import argparse
from collections import Counter
import gzip
import json

from study import EX, HERE, ROOT, JOBS, digest
from controls import controls
from scanner.authorization.rule import classify


def read(path):
    return json.loads(path.read_bytes())


def rows(group,host,method):
    entry, = (row for row in group['entries'] if row['entry']['host']==host and
              row['entry']['signature'].split('(')[0]==method)
    assert entry['entry']['bytecode'] and 'error' not in entry
    return entry['decisions']


def validate(row):
    assert classify(row['graph']) == {'feasible':row['feasible'],'risk':row['risk']}
    if row['variation']:
        probe = row['variation']
        assert classify(probe['graph'])['feasible'] == probe['feasible']
    for record in row['onward']:
        assert classify(record['graph']) == {'feasible':True,'risk':row['risk']}


def score(archive):
    runs = archive['project_runs']
    old = archive['original_frontend']
    prior = read(EX/'329-cross-frame-account-decision/results.json')
    cohort = read(ROOT/'datasets/cohorts/overgrant-r412-v2.json')
    baseline = prior['experiment_root_status']
    assert len(baseline)==57 and baseline.keys() <= cohort['included'].keys()
    assert set(runs)==set(JOBS) and set(old)==set(JOBS[:2])
    counts = Counter()
    for job,project in runs.items():
        assert project['build_groups'] or project['uncompiled']
        counts['compiled_profiles'] += bool(project['build_groups'])
        counts['entries'] += len(project['entries'])
        for e in project['entries']:
            assert 'error' not in e
            counts['entries_with_risk'] += any(d['risk']==[True] for d in e['decisions'])
            for d in e['decisions']:
                assert e['entry']['bytecode']
                validate(d)
                counts['decisions'] += 1
                counts['risk_decisions'] += d['risk']==[True]
        if job in old:
            assert not old[job]['normalizations']
            for k in ('config','compiler_sha256','sources','uncompiled'):
                assert old[job][k] == project[k]
            assert [e['entry'] for e in old[job]['entries']] == [e['entry'] for e in project['entries']]
            for e in old[job]['entries']:
                for d in e['decisions']:
                    validate(d)

    pair,vault = JOBS[:2]
    helper = ('LeetSwapV2Pair','_transferFeesSupportingTaxTokens')
    sale = ('ProtocolFeeVault','sellTokenForLRC')
    payment, = rows(runs[pair],*helper)
    assert payment['site'][:2]==['LeetSwapV2Pair.sol',864]
    assert rows(old[pair],*helper)==[payment] and not rows(old[vault],*sale)
    normal = rows(runs[pair],'LeetSwapV2Pair','swap')
    assert len(normal)==2 and len({d['operands']['object'] for d in normal})==2
    assert all(d['site']==payment['site'] and d['operands']['scope']==payment['operands']['scope']
               and d['bases']==['configured asset'] for d in normal)
    branches = rows(runs[vault],*sale)
    assert len(branches)==2 and len({d['operands']['scope'][1] for d in branches})==2
    seller, = [d for d in branches if d['onward']]
    follow, = seller['onward']
    assert follow['method']=='sellToken' and follow['site'][:2]==['ProtocolFeeVault.sol',893]
    assert seller['site'][:2]==['ProtocolFeeVault.sol',422]
    for d in [payment,*branches]:
        assert d['feasible'] and d['risk']==[True] and not d['bases'] and d['variation']['feasible']
        assert d['operands']['scope'][0]=='S' and d['operands']['object']=='A0'

    legal = {}
    for job,host,fn,n,risk in [
        (pair,'LeetSwapV2Pair','swap',2,False), (vault,'ProtocolFeeVault','fundDAO',2,False),
        (JOBS[2],'UTBFeeCollector','redeemFees',1,False), (JOBS[3],'LevErc20','sweepToken',1,False),
        (JOBS[4],'StakingRewards','recoverERC20',1,False), (JOBS[5],'Limbo','claimSecondaryRewards',1,True),
    ]:
        found = rows(runs[job],host,fn)
        assert len(found)==n and all(x['feasible'] and x['risk']==[risk] for x in found)
        legal[f'{host}.{fn}'] = dict(job=job, decisions=n, false_positive=risk)
    bits = {}
    variants = controls()
    for name,group in variants.items():
        if name=='renamed':
            group['typed'] = group.pop('direct')
        assert set(group)=={'typed','viaHelper','bySignature','bySelector','committed','forwardDonation',
                            'sendUnknown','otherOperation','prepareOnly'}
        for key,found in group.items():
            if key in ('sendUnknown','otherOperation','prepareOnly'):
                assert not found
                continue
            d, = found
            validate(d)
            assert d['feasible'] and d['risk']==[key=='forwardDonation']
            assert d['variation']['feasible'] == (key!='committed')
            assert d['graph']==variants['original'][key][0]['graph']
        bits[name] = {k:[r['risk'][0] for r in ds] for k,ds in group.items()}
    corpus = dict(baseline)
    for key in ('12','52'):
        assert corpus[key]=='no_matching_witness'
        corpus[key]='experiment_source_bytecode'
    return dict(profile_totals=counts, default_source_strict=37, experiment_root_status=corpus,
                experiment_strata=Counter(corpus.values()), legal_entries=legal, compiled_controls=bits)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--freeze',type=str)
    args=p.parse_args()
    if args.freeze:
        from pathlib import Path
        raw = Path(args.freeze).read_bytes()
    else:
        for path,h in read(HERE/'manifest.json')['sha256'].items():
            assert digest((ROOT/path).read_bytes())==h,path
        raw = (HERE/'runs.json.gz').read_bytes()
    result = score(json.loads(gzip.decompress(raw)))
    if args.freeze:
        (HERE/'runs.json.gz').write_bytes(raw)
        (HERE/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    else:
        assert result==read(HERE/'results.json')
    print(dict(result['profile_totals']), dict(result['experiment_strata']))
