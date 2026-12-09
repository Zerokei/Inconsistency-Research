"""Read-only replay with the frozen solver, including the alarm multiset and evidence spans."""
from collections import Counter

from evaluate import (BASE,HERE,ROOT,allowance_trace,canonical,compare,digest,load_scorer,read,root_locations,
                      selected_entry_count,frozen_solver)


def verify():
    lock = read(HERE/'manifest.json')
    result = read(HERE/'results.json')
    assert digest((BASE/'manifest.json').read_bytes())==lock['baseline_sha256']
    assert digest((ROOT/lock['source_index']).read_bytes())==lock['source_index_sha256']
    assert digest((BASE/'alarms.json.gz').read_bytes())==read(BASE/'results.json')['alarms_sha256']
    for file,key in [('alarms.json.gz','alarms_sha256'),('changes.json','changes_sha256'),
                     ('graphs.json.gz','graphs_archive_sha256'),('panel.json.gz','panel_sha256'),('scanner.tar.gz','archive_sha256')]:
        assert digest((HERE/file).read_bytes())==result[key]
    assert lock['implementation_sha256']==result['implementation_sha256']
    prior, current = read(BASE/'alarms.json.gz'),read(HERE/'alarms.json.gz')
    delta, all_graphs = read(HERE/'changes.json'),read(HERE/'graphs.json.gz')
    prior_panel = {(x['profile'],canonical(x['after']['entry'])):x['after'] for x in read(BASE/'panel.json.gz')}
    roots, old_roots = [], []
    check_root = load_scorer()
    for name,row in [(x['profile'],x['after']) for x in read(HERE/'panel.json.gz')]:
        old_row = prior_panel.pop((name,canonical(row['entry'])))
        assert old_row['semantic_front']==row['semantic_front']
        roots.extend(root_locations(check_root,name,row))
        old_roots.extend(root_locations(check_root,name,old_row))
        if row['entry']['host']=='TalosStrategyStaked':
            assert allowance_trace(row)==result['talos']
    assert not prior_panel and roots==old_roots==result['gt_locations']
    paths = 0
    with frozen_solver(HERE,result['implementation_sha256'],['rule.py','relations.py']) as solve:
        for name in lock['profiles']:
            counts = result['full_profiles'][name]
            payload = all_graphs[name]
            assert digest(canonical(payload))==counts['graphs_sha256']
            assert compare(prior[name]['after'],current[name])==delta[name]
            entries = payload['entries']
            assert (len(entries),selected_entry_count(entries))==(counts['entries'],counts['after_alerted_entries'])
            groups = [g for e in entries for g in e['graphs']]
            paths += len(groups)
            for g,answer in zip(groups,solve([g['graph'] for g in groups]),strict=True):
                assert answer=={k:g[k] for k in ('feasible','risk')}
            replayed = []
            for row in entries:
                entry=row['entry']
                seen = set()
                for d in row['decisions']:
                    group=row['graphs'][d['graph']]
                    assert d['risk']==[group['risk'][group['decisions'].index(d['edge'])]]
                    if any(d['risk']):
                        key = canonical([d[k] for k in ('family','kind','site','operands')])
                        if 'empty_arrays' in d.get('semantic_evidence',{}) and key in seen:
                            continue
                        seen.add(key)
                        replayed.append(dict(family=d['family'],path=entry['file'],line=entry['line'],contract=entry['host'],
                                             entry=entry['signature'],site=d['site'],effect=d['effect'],decision=d['kind']))
            assert Counter(map(canonical,replayed))==Counter(map(canonical,current[name]))
    print(f"{len(all_graphs)} profiles, {paths} path graphs, {sum(map(len,current.values()))} alerts; roots and Talos spans verified")


if __name__=='__main__':
    verify()
