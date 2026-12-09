"""Freeze selected CLI outputs and re-solve both versions' graphs without a model call."""
from collections import Counter
import gzip
import runpy
import sys
from pathlib import Path

from regression import (HERE, BASE, ROOT, PANEL, STAX, MINTER, SHADOW, FIXTURE,
                        canonical, digest, read, selected, write)
from scanner.authorization.decider import CreditDecider
from scanner.routing_review import request_bytes

history = runpy.run_path(str(BASE/'evaluate.py'))
solver = history['frozen_solver']
known_root = history['load_scorer']()


def collect(work):
    fingerprint, archive = history['package'](HERE/'scanner.tar.gz')
    base_version = read(BASE/'results.json')['implementation_sha256']
    outputs = []
    for name in PANEL:
        before, after = (read(work/name/phase/'report.json') for phase in ('before','after'))
        assert before['implementation_sha256']==base_version and after['implementation_sha256']==fingerprint
        for field in ('sources','compiled','config_sha256','compiler'):
            assert before[field]==after[field], (name,field)
        assert before['compiled'] and after['run_config']['authorization_graph']['semantic_decider']=='source-proposals/v3'
        pair = {phase:list(selected(work,name,phase)) for phase in ('before','after')}
        assert [r['entry'] for r in pair['before']]==[r['entry'] for r in pair['after']]
        outputs.append(dict(profile=name,source_manifest_sha256=digest(canonical(before['sources'])),
            compiler=before['compiler'],config_sha256=before['config_sha256'],**pair))
    (HERE/'panel.json.gz').write_bytes(gzip.compress(canonical(outputs),mtime=0))
    summary = evaluate(outputs, fingerprint)
    summary.update(implementation_sha256=fingerprint,archive_sha256=archive,
                   panel_sha256=digest((HERE/'panel.json.gz').read_bytes()))
    write(HERE/'results.json', summary)


def evaluate(outputs, fingerprint):
    lock = read(HERE/'manifest.json')
    assert digest((ROOT/lock['source_index']).read_bytes())==lock['source_index_sha256']
    assert digest((HERE/'FeeSchedule.sol').read_bytes())==lock['fixture_sha256']
    assert digest((BASE/'scanner.tar.gz').read_bytes())==lock['baseline_archive_sha256']
    receipts = {}
    for name, pin in [('requests','request-lock'),('fee-requests','fee-lock')]:
        raw = HERE/(name+'.json')
        assert digest(raw.read_bytes())==read(HERE/(pin+'.json'))['sha256']
        for key, body in read(raw).items():
            assert digest(request_bytes('decider',body))==key
            receipt = CreditDecider(HERE/'receipts',False,False).binary(body['state'],body['questions'])
            assert receipt['status']=='cache' and receipt['choice']
            receipts[key] = receipt['choice']
    assert len(receipts)<=lock['budget']['max_unique_requests']
    tally, details, locations = Counter(), [], []
    version = read(BASE/'results.json')['implementation_sha256']
    with solver(BASE,version,['rule.py','relations.py']) as old, solver(HERE,fingerprint,['rule.py','relations.py']) as new:
        for item in outputs:
            name = item['profile']
            for a,b in zip(item['before'], item['after'],strict=True):
                entry=b['entry']
                signature=entry['signature'].split('(')[0]
                assert entry==a['entry'] and signature in PANEL[name]
                counts={}
                for label,row,solve in [('before',a,old),('after',b,new)]:
                    graphs=row['graphs']
                    for group,z in zip(graphs,solve([g['graph'] for g in graphs]),strict=True):
                        assert z=={k:group[k] for k in ('feasible','risk')}
                    counts[label]=sum(any(d['risk']) for d in row['decisions'])
                    for d in row['decisions']:
                        group=graphs[d['graph']]
                        assert d['risk']==[group['risk'][group['decisions'].index(d['edge'])]]
                def key(d):
                    return canonical([d[k] for k in ('site','effect','family','kind','operands')])
                assert Counter(map(key,a['decisions']))==Counter(map(key,b['decisions']))
                removed = Counter(key(d) for d in a['decisions'] if any(d['risk'])) - Counter(
                    key(d) for d in b['decisions'] if any(d['risk']))
                added = Counter(key(d) for d in b['decisions'] if any(d['risk'])) - Counter(
                    key(d) for d in a['decisions'] if any(d['risk']))
                assert not added
                for d in b['decisions']:
                    for c in d.get('policy_guards',[]):
                        review = c['review']
                        assert receipts[review['request_sha256']]==review['choice'] and review['status']=='cache'
                    if root:=known_root(name,entry,d):
                        previous, = [other for other in a['decisions'] if key(other)==key(d)]
                        assert previous['risk']==d['risk']==[True]
                        locations.append(dict(root=int(root),entry=entry['signature'],site=d['site'][:3],kind=d['kind']))
                if name==STAX and signature=='notifyRewardAmount':
                    d,=b['decisions']
                    assert d['kind']=='dispatch target' and d['risk']==[False] and sum(removed.values())==1
                    group=b['graphs'][d['graph']]
                    matches=[(i,e) for i,e in enumerate(group['graph']['edges']) if e['kind']=='ALLOWS'
                             and e['slot']=='target' and e['dst']==group['graph']['edges'][d['edge']]['dst']]
                    i,edge=matches[0]
                    sites={s['site'][1] for s in group['sources'][str(i)] if s['role']=='evidence'}
                    assert sites=={57,216} and len(edge['support'])==2
                    trace=dict(decision=d['edge'],basis=i,effect=d['site'],sites=sorted(sites),
                               support=edge['support'],guard=d['policy_guards'][0])
                else:
                    assert not removed
                if name==MINTER:
                    assert all(any(c['site'][1]==57 and c['review']['choice']=='yes' for c in d['policy_guards'])
                               and d['risk']==[False] for d in b['decisions'])
                if name==FIXTURE:
                    x,y=b['decisions']
                    assert x['policy_guards'][0]['review']['choice']=='no' and 'policy_guards' not in y
                    assert all(d['risk']==[True] and 'contract caller policy' not in d['basis_sources'] for d in (x,y))
                if name==SHADOW:
                    credit,=[d for d in b['decisions'] if d['site'][1]==687 and d['kind']=='ledger credit']
                    assert credit['risk']==[True] and 'policy_guards' not in credit
                tally.update(dict(entries=1,decisions=len(b['decisions']),**counts,added=sum(added.values()),
                                  removed=sum(removed.values())))
                details.append(dict(profile=name,entry=entry,decisions=len(b['decisions']),**counts))
    assert sorted(x['root'] for x in locations)==[31,31,72,133,133]
    assert {r['profile'] for r in details}==set(PANEL)
    return dict(counts=dict(tally),entries=details,gt_locations=locations,stax=trace,
                role_choices=dict(Counter(receipts[k] for k in read(HERE/'requests.json'))),
                account_write_choices=dict(Counter(receipts[k] for k in read(HERE/'fee-requests.json'))))


if __name__=='__main__':
    if len(sys.argv)>1:
        collect(Path(sys.argv[1]))
    result=read(HERE/'results.json')
    assert digest((HERE/'scanner.tar.gz').read_bytes())==result['archive_sha256']
    assert digest((HERE/'panel.json.gz').read_bytes())==result['panel_sha256']
    checked=evaluate(read(HERE/'panel.json.gz'),result['implementation_sha256'])
    assert all(result[k]==v for k,v in checked.items())
    print(checked['counts'], 'GT', [x['root'] for x in checked['gt_locations']])
