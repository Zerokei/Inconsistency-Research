"""Compare the 0.3.7 paper FP ledger to frozen source scopes and 0.3.2 alerts."""
import argparse
import hashlib
import json
import runpy
from collections import Counter, defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
DEV_B1 = EX / '99-initialization-audit/syntax-fix/scope.json'
DEV_E3 = EX / '215-entitlement-credit/census.json'
PANEL = EX / '220-direct-debit/manifest.json'
SELECTED_PANEL = EX / '234-economic-taint-regression/panel.json'
RELEASE = EX / '238-economic-taint-budget-replay/v1/release.json'
BEAN = EX / '278-e1-bean-target-set/manifest.json'
NARROW = EX / '283-scanner-r405-evaluation'
PREVIOUS = EX / '284-scanner-audit-scope'
CURRENT = EX / '303-scanner-037-full-rescan'
HELPER = EX / '304-b1-fp-attribution/compare.py'
shared = runpy.run_path(str(HELPER))
read, functions, source_archive = (shared[k] for k in ('read', 'functions', 'source_archive'))

# Both answers were read for each of these groups. Same coordinates alone do not
# establish that two decisions identify the same unauthorized operation.
CLAIM_REVIEWS = {
    'Phoenix Finance / leveragedPool/project/Phoenix Finance / leveragedPool/version-init': '首次调用 initialize 消耗初始化机会并将 rebalanceTol 设为固定值。',
    'GYM Network/project/gym-bank-normal-claim-pool-allowance': '发放奖励时向 singlePoolAddress approve，同额转账后该额度仍可能保留。',
    'Loopring / ProtocolFeeVault/project/loopring-seller-factory-exchange-standing-allowance': 'sellToken 为工厂指定的 exchange 写入 MAX_UINT 额度。',
    'formal-c4-vader-2021-04-production-v2/vader-addliquidity-surplus-ownership': 'Pools 按未入账余额向指定 member 分配 LP units。',
    'formal-c4-vader-2021-04-production-v2/vader-syncsynth-exclusive-interest': 'Pools 销毁本池 synth 余额并调减 units，两版都将该效果归于 Router 的利息结算流程。',
    'formal-c4-yield/yield-pool-funded-lp-burn-recipient': 'Pool 销毁预存 LP 份额，将赎回资产发给指定接收人。',
    'formal-c4-yield/yield-pool-unaccounted-liquidity-mint-recipient': 'Pool 按未入账的存入资产向指定接收人增发 LP 份额。',
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(path):
    return path.relative_to(ROOT).as_posix()


def signature(detector, item, source_sha):
    fields = [detector, item['review_task_id'], source_sha, item['contract'], item['entry'], item['line'], item['answer']]
    payload = json.dumps(fields, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(payload).hexdigest()


class SourceIndex:
    def __init__(self, sources):
        self.sources = sources
        self.by_owner = defaultdict(list)
        self.by_body = defaultdict(list)
        for sha, path in sorted(sources.items()):
            for (owner, name), declarations in functions(path, sha).items():
                for decl in declarations:
                    if decl['body_sha256']:
                        self.by_owner[owner, name].append((sha, decl))
                        self.by_body[name, decl['body_sha256']].append(sha)

    def locate(self, alert, owner, name, target):
        sha = alert['source_sha256']
        if sha in self.sources:
            return {'state': 'same_file', 'sha256': sha}
        candidates = self.by_owner[owner, name] + self.by_owner[alert['contract'], name]
        for field, state in [('declaration_sha256', 'same_declaration'), ('body_sha256', 'same_body')]:
            for prior_sha, declaration in candidates:
                if declaration[field] == target[field]:
                    return {'state': state, 'sha256': prior_sha, 'line': declaration['line']}
        # An older overload, a changed implementation or an identical body under a
        # different owner calls for inspection and cannot establish absence.
        if candidates or self.by_body.get((name, target['body_sha256'])):
            raise ValueError(('unresolved source comparison', alert['id'], owner, name))
        return {'state': 'absent'}


def bind_current(alert, run):
    sha = alert['source_sha256']
    name = alert['entry'].partition('(')[0].rsplit('.', 1)[-1]
    declarations = functions(source_archive(sha, run), sha)
    matches = [(owner, name, d) for (owner, fname), ds in declarations.items() if fname == name
               for d in ds if d['line'] == alert['line'] and d['body_sha256']]
    if len(matches) != 1:
        raise ValueError(('current source line did not identify one implementation', alert['id'], matches))
    return matches[0]


def old_sources(case_ids, development, pinned):
    dev, registered = {}, {}
    for units, field in development:
        projects = {u['project'] for u in units if any(p.split('/')[2] in case_ids for p in u[field])}
        for u in units:
            if u['project'] in projects and u['sha'] not in dev:
                dev[u['sha']] = next(ROOT / p for p in u[field] if (ROOT / p).is_file() and digest(ROOT / p) == u['sha'])
    for case in sorted(case_ids):
        reports = sorted((NARROW / 'runs/test_cases' / case).glob('*/report.json'))
        if not reports:
            raise ValueError(('missing registered project', case))
        for path in reports:
            report = read(path)
            pinned[relative(path)] = digest(path)
            # Frozen reports contain the original machine's absolute path.
            root = ROOT / 'experiments' / report['source_root'].split('/experiments/', 1)[1]
            for source in report['sources']:
                registered.setdefault(source['sha256'], root / source['path'])
    if not dev or not registered:
        raise ValueError(('empty historical source scope', sorted(case_ids)))
    return SourceIndex(dev), SourceIndex(registered)


def previous_decisions(cases, reports, pinned):
    exact, by_entry, by_name = defaultdict(list), defaultdict(list), defaultdict(list)
    for meta in reports.values():
        if not cases.intersection(meta['cases']):
            continue
        path = PREVIOUS / meta['path']
        file_hash = digest(path)
        assert file_hash == meta['sha256'], path
        pinned[relative(path)] = file_hash
        report = read(path)
        hashes = {s['path']: s['sha256'] for s in report['sources']}
        for detector, block in report['detectors'].items():
            for i, item in enumerate(block['items']):
                sha = hashes[item['path']]
                ref = {'report': relative(path), 'item': i, 'status': item['status']}
                symbol = (detector, item['contract'], item['entry'])
                by_name[detector, item['contract'], item['entry'].partition('(')[0]].append(ref)
                by_entry[symbol + (sha, item['line'])].append(ref)
                if item['status'] == 'confirmed':
                    exact[signature(detector, item, sha)].append(ref)
    return exact, by_entry, by_name


def build():
    scan_manifest = read(CURRENT / 'manifest.json')
    jobs = read(CURRENT / 'projects.json')
    groups = read(CURRENT / 'scores.json')['claim_groups']['paper']['fp_groups']
    registered = read(NARROW / 'evaluation-roots.json')['cases']['test_cases']
    panel = read(PANEL)['samples']
    selected = set()
    for row in read(SELECTED_PANEL):
        if row['family'] == 'debit':
            # Three no-candidate rows retain only the name. Resolve each to one signature in its exact source.
            matches = [s for s in panel if s['source'] == row['source'] and row['name'] in
                       (s['host'] + '.' + s['signature'], s['host'] + '.' + s['function'])]
            assert len(matches) == 1, row
            selected.add((row['source'], matches[0]['host'] + '.' + matches[0]['signature']))
    assert selected == {(s['source'], s['host'] + '.' + s['signature']) for s in panel}
    for path, expected in read(RELEASE)['evaluation'].items():
        assert digest(EX / path) == expected, path
    bean_case = read(BEAN)['case']
    development = [(read(DEV_B1)['units'], 'paths'), (read(DEV_E3), 'aliases')]
    old_reports = read(PREVIOUS / 'scores.json')['reports']
    files = [DEV_B1, DEV_E3, PANEL, SELECTED_PANEL, RELEASE, BEAN, HELPER, NARROW / 'evaluation-roots.json', PREVIOUS / 'scores.json',
             CURRENT / 'manifest.json', CURRENT / 'projects.json', CURRENT / 'scores.json', ROOT / scan_manifest['cohort'],
             ROOT / scan_manifest['registry_snapshot'], EX / '301-overgrant-evaluation-r412/results.json']
    override = {}
    for subfolder in ('compiler-retest', 'runtime-retest'):
        project_file = CURRENT / subfolder / 'projects.json'
        files.append(project_file)
        override.update({j: project_file.parent for j in read(project_file)})
    pins = {relative(p): digest(p) for p in files}
    cohort = read(ROOT / scan_manifest['cohort'])
    assert cohort['registry_sha256'] == scan_manifest['registry_sha256']
    unique = defaultdict(set)
    for members in groups.values():
        for job, aid, detector in members:
            unique[job].add((aid, detector))
    audits, alarms = {}, {}
    for job, ids in sorted(unique.items()):
        cases = set(jobs[job]['cases'])
        projects = {registered[c.split('/', 1)[1]]['project'] for c in cases}
        case_ids = {case for case, meta in registered.items() if meta['project'] in projects}
        dev, narrow = old_sources(case_ids, development, pins)
        audits[job] = {'cases': sorted(cases), 'historical_project_cases': sorted(case_ids),
                       'development_sources': sorted(dev.sources), 'registered_sources': sorted(narrow.sources)}
        run = override.get(job, CURRENT)
        log = run / 'alerts' / (job + '.json')
        pins[relative(log)] = digest(log)
        by_id = {a['id']: a for a in read(log)['alerts']}
        exact, by_entry, by_name = previous_decisions(cases, old_reports, pins)
        alarms[job] = {}
        for aid, detector in sorted(ids):
            a = by_id[aid]
            assert detector == a['detector']
            owner, name, declaration = bind_current(a, run)
            symbol = (detector, a['contract'], a['entry'])
            row = {'detector': detector, 'contract': a['contract'], 'entry': a['entry'], 'line': a['line'],
                   'source_sha256': a['source_sha256'], 'declaration_owner': owner, 'current_log': relative(log),
                   'development': dev.locate(a, owner, name, declaration),
                   'registered': narrow.locate(a, owner, name, declaration),
                   'identical_prior_answers': exact[aid],
                   'prior_at_same_location': by_entry[symbol + (a['source_sha256'], a['line'])],
                   'prior_at_same_symbol': by_name[detector, a['contract'], a['entry'].partition('(')[0]]}
            if detector == 'E1':
                row['in_development_entry_panel'] = any(s['case_id'] in case_ids and s['host'] in (a['contract'], owner)
                    and s['signature'] == a['entry'] for s in panel)
                # The subsequent E1 addition selected one Bean entry. None of the 23 groups belongs to Bean.
                assert bean_case not in case_ids, job
            alarms[job][aid] = row
    rows = {}
    for group, members in sorted(groups.items()):
        records = [alarms[job][aid] for job, aid, _ in members]
        absent = {inv: all(r[inv]['state'] == 'absent' for r in records) for inv in ('development', 'registered')}
        same_answer = any(r['identical_prior_answers'] for r in records)
        confirmed = any(m['status'] == 'confirmed' for r in records for m in r['prior_at_same_location'])
        if same_answer:
            prior = 'identical_answer'
        elif confirmed and group in CLAIM_REVIEWS:
            prior = 'same_claim_reviewed'
        elif confirmed or group in CLAIM_REVIEWS:
            raise ValueError(('claim review mismatch', group))
        else:
            prior = 'no_matching_confirmation'
        rows[group] = {'members': members, 'all_entries_absent': absent, 'previous': prior}
        if group in CLAIM_REVIEWS:
            rows[group]['review'] = CLAIM_REVIEWS[group]
        if all(r['detector'] == 'E1' for r in records):
            rows[group]['all_outside_E1_development_panel'] = all(not r['in_development_entry_panel'] for r in records)
    summary = Counter(r['previous'] for r in rows.values())
    scope = Counter((r['all_entries_absent']['development'], r['all_entries_absent']['registered']) for r in rows.values())
    assert not (scope[False, True] or scope[True, False]), scope
    cross = defaultdict(Counter)
    family = defaultdict(Counter)
    for row in rows.values():
        scope_state = 'absent' if row['all_entries_absent']['development'] else 'present'
        cross[scope_state][row['previous']] += 1
        for detector in sorted({detector for _, _, detector in row['members']}):
            family[detector][scope_state] += 1
    counts = {'groups': len(rows), 'alerts': sum(map(len, alarms.values())), 'audit_jobs': len(audits),
              'by_prior': dict(sorted(summary.items())), 'all_entries_absent_in_both': scope[True, True],
              'entry_present_in_both': scope[False, False], 'scope_by_prior': cross, 'scope_by_reporting_detector': family,
              'E1_development_entries': len(selected), 'E1_only_present_source_outside_panel': sum(
                  r.get('all_outside_E1_development_panel', False) and not r['all_entries_absent']['development'] for r in rows.values())}
    manifest = {'experiment': 307, 'question': '0.3.7 正式库的独立 FP 有多少涉及旧输入不存在的实现，有多少在 0.3.2 全项目扫描时已经出现？',
                'registry_version': scan_manifest['registry_version'], 'registry_sha256': scan_manifest['registry_sha256'],
                'cohort': scan_manifest['cohort'], 'paper_roots': scan_manifest['root_counts']['paper'],
                'selection': '实验 303 最终正式库按根因归并的全部已裁 FP。历史确认与源码范围分别对齐。',
                'models': [], 'model_requests': 0, 'counts': counts, 'inputs_sha256': dict(sorted(pins.items()))}
    return {'manifest.json': manifest, 'groups.json': {'groups': rows, 'alerts': alarms, 'historical_inventories': audits}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='rebuild the two derived files')
    args = parser.parse_args()
    results = build()
    for filename, value in results.items():
        path = HERE / filename
        data = json.dumps(value, ensure_ascii=False, indent=2) + '\n'
        if args.write:
            path.write_text(data, encoding='utf-8')
        elif path.read_text(encoding='utf-8') != data:
            raise ValueError(('frozen output differs', path))
    print(json.dumps(results['manifest.json']['counts'], ensure_ascii=False))


if __name__ == '__main__':
    main()
