"""Re-solve the frozen graphs and compare them with the preceding source-selected panel."""
from collections import Counter
from contextlib import contextmanager
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / '366-scoped-transfer-checks'


def read(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == '.gz' else data)


def digest(payload):
    return sha256(payload).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def decision_key(d):
    return canonical([d[k] for k in ('site', 'effect', 'family', 'kind', 'operands', 'feasible', 'risk')])


def analyze(rows, solve):
    baseline = {(r['profile'], canonical(r['after']['entry'])): r['after'] for r in read(BASE / 'panel.json.gz')}
    summary = []
    for item in rows:
        row = item['after']
        old = baseline.pop((item['profile'], canonical(row['entry'])))
        assert old['semantic_front'] == row['semantic_front'] and old['limitations'] == row['limitations']
        assert Counter(map(decision_key, old['decisions'])) == Counter(map(decision_key, row['decisions']))
        groups = row['graphs']
        types = Counter()
        for group, answer in zip(groups, solve([g['graph'] for g in groups]), strict=True):
            assert answer == {k: group[k] for k in ('risk', 'feasible')}
            assert group['decisions'] == [i for i,e in enumerate(group['graph']['edges']) if e['kind']=='DECIDES']
            types.update(e['kind'] for e in group['graph']['edges'])
        for d in row['decisions']:
            path = groups[d['graph']]
            assert [path['risk'][path['decisions'].index(d['edge'])]] == d['risk']
            assert path['feasible'] == d['feasible']
        summary.append(dict(profile=item['profile'], host=row['entry']['host'], entry=row['entry']['signature'],
                            decisions=len(row['decisions']), alarms=sum(any(d['risk']) for d in row['decisions']),
                            types=dict(types)))
    assert not baseline
    return summary


@contextmanager
def frozen_solver(study, fingerprint, modules):
    with TemporaryDirectory() as work:
        with tarfile.open(study / 'scanner.tar.gz') as archive:
            contents = {m.name.removeprefix('scanner/'): digest(archive.extractfile(m).read()) for m in archive}
            assert digest(canonical(contents)) == fingerprint
            for name in modules:
                (Path(work) / name).write_bytes(archive.extractfile('scanner/authorization/' + name).read())

        def solve(graphs):
            proc = subprocess.run([sys.executable, str(Path(work) / 'rule.py')], input=json.dumps(graphs),
                                  capture_output=True, text=True, check=True)
            return json.loads(proc.stdout)

        yield solve


def verify():
    manifest = read(HERE / 'manifest.json')
    result = read(HERE / 'results.json')
    assert manifest['implementation_sha256'] == result['implementation_sha256']
    root = HERE.parents[1]
    assert digest((root / manifest['source_index']).read_bytes()) == manifest['source_index_sha256']
    for pin in manifest['additional_projects'].values():
        source = root / 'datasets/scanner_inputs/r405/projects' / pin['directory'] / 'provenance.json'
        assert digest(source.read_bytes()) == pin['provenance_sha256']
    assert digest((BASE / 'manifest.json').read_bytes()) == manifest['baseline_sha256']
    assert digest((BASE / 'panel.json.gz').read_bytes()) == read(BASE / 'results.json')['panel_sha256']
    for name, key in [('panel.json.gz','panel_sha256'), ('holdout.json.gz','holdout_sha256'), ('alarms.json.gz','alarms_sha256'), ('scanner.tar.gz','archive_sha256')]:
        assert digest((HERE / name).read_bytes()) == result[key]
    roots = Counter(r for row in read(BASE / 'results.json')['entries'] for r in row['roots'])
    assert dict(roots) == result['same_root_alarms']
    for name, versions in read(HERE / 'alarms.json.gz').items():
        old, new = (Counter(map(canonical,versions[k])) for k in ('before','after'))
        changes = versions['new_alarm_evidence']
        assert all(c['prior_D'] and set(c['before']) - set(c['after']) == {'role check'} for c in changes)
        counts = result['full_profiles'][name]
        assert counts['added'] == len(changes)
        assert (old.total(), new.total(), (new-old).total(), (old-new).total()) == tuple(
            counts[k] for k in ('before', 'after', 'added', 'removed'))
    with frozen_solver(BASE, read(BASE / 'manifest.json')['after'], ['rule.py']) as previous:
        old = [d for row in read(BASE / 'panel.json.gz') for d in row['after']['decisions']]
        assert previous([d['graph'] for d in old]) == [{k: d[k] for k in ('risk','feasible')} for d in old]
    with frozen_solver(HERE, result['implementation_sha256'], ['rule.py', 'relations.py']) as solve:
        panel = read(HERE / 'panel.json.gz')
        assert {(p['profile'], canonical(p['entry'])) for p in manifest['entries']} == {
            (p['profile'], canonical(p['after']['entry'])) for p in panel}
        rows = analyze(panel, solve)
        assert rows == result['entries']
        observed_edges = set()
        for run in read(HERE / 'holdout.json.gz'):
            observed_edges.update(e['kind'] for g in run['graphs'] for e in g['graph']['edges'])
            answers = solve([g['graph'] for g in run['graphs']])
            assert answers == [{k: g[k] for k in ('risk','feasible')} for g in run['graphs']]
            assert len(answers) == result['additional_projects'][run['project']][run['profile']]['path_graphs']
        assert observed_edges == {'FLOW', 'HOLDS', 'ISSUES', 'PARTY', 'BIND', 'DECIDES', 'ALLOWS'}
    print(f"{len(rows)} paired entries, {sum(r['decisions'] for r in rows)} decisions, "
          f"{sum(r['alarms'] for r in rows)} alarms; verified both additional projects")


if __name__ == '__main__':
    verify()
