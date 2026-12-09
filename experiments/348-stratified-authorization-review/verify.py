"""Replay the sample, check decisions against the frozen graphs and source, and recount."""
import argparse
from collections import Counter
from functools import lru_cache


from sample import BASE, DEV, HERE, MAY, SEPTEMBER, PREV, ROOT, digest, inputs, profile_table, read, sample, source, write
from run_cohort import baseline


RELATIONS = {
    'holder_instruction', 'scoped_role', 'bound_object', 'alternative_authority',
    'no_decision', 'accounting_only', 'derived_settlement', 'consumed_right', 'funded_credit',
}
AUTHORITY_FORMS = {'signed_terms', 'nft_operator', 'holder_self', 'account_allowance', 'loan_acknowledgement'}
# These four annotated examples illustrate the comparison in the report.
EXAMPLES = {
    'formal-c4-spartan--1/36/0': ('Spartan', (105, 106, 108, 109, 110, 111, 134, 135)),
    'formal-c4-backd--1/39/1': ('Backd', (149, 150, 152, 154, 156, 157, 168, 169, 172, 173)),
    'formal-c4-lens--1/63/0': ('Lens', (224, 228, 333, 337, 338, 413, 426, 427)),
    'deployment-2b23f261144abc57--1/22/0': ('BancorNetwork #55', (547, 548)),
}


def verify(freeze):
    lock = read(HERE/'manifest.json')
    for path, key in ((ROOT/lock['cohort'], 'cohort_sha256'),
                      (ROOT/lock['source_profiles'], 'source_profiles_sha256'),
                      (ROOT/'datasets/manifest.json', 'cohort_manifest_sha256'),
                      (PREV/'artifacts.json', 'previous_artifacts_sha256'),
                      (DEV/'artifacts.json', 'panel_artifacts_sha256'),
                      (BASE/'artifacts.json', 'baseline_artifacts_sha256')):
        assert digest(path.read_bytes()) == lock[key], path
    assert digest((HERE/'sample.json').read_bytes()) == lock['selection']['snapshot_sha256']
    _, runs = inputs()
    assert SEPTEMBER not in runs
    runs[SEPTEMBER] = read(HERE/'september.json.gz')
    profiles = {f'{k}--{i}': p for (k, i), p in profile_table().items()}
    units = {n: {u['path']: u for u in profiles[n]['sources']} for n in runs}
    for name, run in runs.items():
        baseline.validate_profile(run, profiles[name], lock)
        assert len(run['items']) == len(set(map(tuple, run['items'])))
        assert all(q['choice'] in ('yes','no') and q['status']=='cache' for q in run['semantic_requests'])

    @lru_cache(maxsize=256)
    def lines(name, path):
        unit = units[name][path]
        return source(unit['sha256'], unit.get('source_path')).decode().splitlines()

    selected = sample(runs)
    assert selected == read(HERE/'sample.json')
    rows = {r['id']: r for r in selected}
    decisions = read(HERE/'decisions.json')
    assert len(rows) == len(decisions) == len(selected)
    assert set(rows) == {d['id'] for d in decisions}
    may = len(runs[MAY]['items'])
    reviewed = {d['id'] for d in read(PREV/'decisions.json')}
    active = {f'{name}/{i}/{j}' for name, run in runs.items() for i,j in run['items']}
    assert reviewed <= active and all(not k.startswith(MAY+'/') for k in reviewed)
    frame_size = sum(r['stratum_size'] for r in selected)
    assert len(active) == frame_size + len(reviewed) + may

    def group(data):
        return {
            'alerts': len(data),
            'project_labels': len({r['project'] for r in data}),
            'decision_kinds': dict(Counter(r['kind'] for r in data)),
            'families': dict(Counter(r['family'] for r in data)),
            'source_sites': len({
                (units[r['id'].rsplit('/',2)[0]][r['site'][0]]['sha256'], *r['site'][3:])
                for r in data
            }),
        }

    status = Counter()
    groups = {k: [] for k in sorted(RELATIONS)}
    forms = {k: [] for k in sorted(AUTHORITY_FORMS)}
    allowance_basis = Counter()
    evidence = ['# 同一授权关系在源码和冻结图中的对照', '',
                '代码行来自各配置的已校验源码。图依据和风险位直接读取 Scanner 1.0.0.dev11 输出。', '']
    evidence_blocks = {}
    for decision in decisions:
        record = rows[decision['id']]
        name, i, j = record['id'].rsplit('/', 2)
        graph = runs[name]['entries'][int(i)]['decisions'][int(j)]
        state = decision['status']
        assert state in ('fp','known','open') and (state=='known') == bool(record['gt'])
        expected_relations = RELATIONS if state == 'fp' else {'none'}
        assert decision['relation'] in expected_relations
        assert decision['refs'] and decision['why'].strip()
        for path, line in decision['refs']:
            assert 0 < line <= len(lines(name,path)), (record['id'], path, line)
        status[state] += 1
        if state == 'fp':
            groups[decision['relation']].append(record)
        if decision['relation'] == 'holder_instruction':
            forms[decision['authority_form']].append(record)
            if decision['authority_form'] == 'account_allowance':
                labels = set(graph['basis_sources'])
                if not labels:
                    allowance_basis['empty_graph_basis'] += 1
                elif labels & {'paired allowance consumption', 'consumed allowance'}:
                    allowance_basis['explicit_allowance_basis'] += 1
                else:
                    allowance_basis['other_basis_only'] += 1
        else:
            assert 'authority_form' not in decision
        if record['id'] in EXAMPLES:
            title, line_numbers = EXAMPLES[record['id']]
            path = record['entry']['file']
            snippet = [f'{n:>4}  {lines(name,path)[n-1].strip()}' for n in line_numbers]
            bases = '、'.join(f'`{s}`' for s in graph['basis_sources']) or '无'
            constraints = '、'.join(f"{b['axis']}={b['bound']}, when={b['when']}" for b in graph['graph']['bases']) or '无'
            evidence_blocks[record['id']] = [
                f'## {title}', '', f"报警 `{record['id']}`，决定 `{record['kind']}`。", '',
                f"源码 `{path}`，SHA-256 `{units[name][path]['sha256']}`。", '', '```solidity',
                *snippet, '```', '', f'冻结图的依据为 {bases}。风险位为 `{graph["risk"]}`。匿名图中的依据节点为 `{constraints}`，编号只在该图内有效。', '',
                decision['why'], '',
            ]
    for key in EXAMPLES:
        evidence.extend(evidence_blocks[key])

    summary = {
        'profiles': len(runs), 'actual_dev11_alerts': len(active), 'excluded_may': may,
        'excluded_347': len(reviewed), 'frame_alerts': frame_size, 'sample': group(selected),
        'sampled_profiles': len({r['id'].rsplit('/',2)[0] for r in selected}),
        'project_labels': len({r['project'] for r in selected}), 'decision_kinds': len({r['kind'] for r in selected}),
        'september_alerts': len(runs[SEPTEMBER]['items']), 'september_cached_questions': len(runs[SEPTEMBER]['semantic_requests']),
        'status': dict(status), 'known_root_ids': sorted({g for r in selected for g in r['gt']}),
        'primary_relations': {k:group(v) for k,v in groups.items()},
        'holder_forms': {k:group(v) for k,v in forms.items()},
        'account_allowance_basis': dict(allowance_basis),
    }
    assert sum(len(v) for v in forms.values()) == len(groups['holder_instruction'])
    md = '\n'.join(evidence)
    checkpoint = {'stage':'verified','profiles':len(runs),'reviewed':len(selected),'status':dict(status)}
    files = ('manifest.json','sample.py','complete_input.py','verify.py','sample.json','september.json.gz',
             'decisions.json','results.json','EVIDENCE.md','REPORT.md','checkpoint.json')
    if freeze:
        write(HERE/'results.json', summary)
        write(HERE/'checkpoint.json', checkpoint)
        (HERE/'EVIDENCE.md').write_text(md)
        write(HERE/'artifacts.json', {f: digest((HERE/f).read_bytes()) for f in files})
    else:
        assert read(HERE/'results.json') == summary
        assert read(HERE/'checkpoint.json') == checkpoint
        assert (HERE/'EVIDENCE.md').read_text() == md
        assert read(HERE/'artifacts.json') == {f: digest((HERE/f).read_bytes()) for f in files}
    print(f"{len(runs)} profiles, {len(active)} alerts, frame {frame_size}, {len(decisions)} reviewed, {dict(status)}")


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--freeze', action='store_true')
    verify(p.parse_args().freeze)
