"""Prepare neutral packets, then run the analyzer in a separate process."""
import argparse
import gzip
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def packets():
    manifest = json.loads((HERE / 'manifest.json').read_bytes())
    registry = gzip.decompress((HERE / 'registry.json.gz').read_bytes())
    assert digest(registry) == manifest['registry_sha256']
    frozen = json.loads(registry)
    assert frozen['registry_version'] == manifest['registry_version']
    rows = {c['case_id']: c for c in frozen['cases']}
    for sample in manifest['samples']:
        case = rows[sample['case_id']]
        folder = ROOT / case['directory']
        units = {}
        aliases = {}
        for src in sample['sources']:
            path = ROOT / src['path']
            assert path.parent == folder / 'buggy' and path.suffix == '.sol'
            assert any(s['path'] == src['path'] and s['sha256'] == src['sha256'] and
                       s.get('target_scope') is None for s in case['source_files'])
            raw = path.read_bytes()
            assert digest(raw) == src['sha256']
            units[src['sha256']] = raw.decode()
            aliases[path.relative_to(folder).as_posix()] = src['sha256']
        # Each selected case has one distinct flattened unit. Refuse silent truncation.
        assert len(units) == 1
        bindings = {'instances': {}, 'bindings': []}
        if sample['bindings']:
            src = sample['bindings']
            path = ROOT / src['path']
            assert path == folder / 'description/assets/instance-bindings.json'
            raw = path.read_bytes()
            assert digest(raw) == src['sha256'] and any(s['path'] == src['path'] and s['sha256'] == src['sha256'] for s in case['assets'])
            graph = json.loads(raw)
            assert graph['schema_version'] == 1
            names = {key: f'I{i}' for i, key in enumerate(graph['instances'])}
            for key, item in graph['instances'].items():
                if 'source_unit' in item:
                    assert item['source_unit'] in aliases
                bindings['instances'][names[key]] = item.get('contract') or '@' + item['role']
            for edge in graph['bindings']:
                assert edge['field']['source_unit'] in aliases
                bindings['bindings'].append([names[edge['from_instance']], edge['field']['declaring_contract'],
                                            edge['field']['name'], names[edge['to_instance']]])
        yield sample['case_id'], {'source': next(iter(units.values())), 'graph': bindings}


def analyze(packet):
    data = json.dumps(packet, ensure_ascii=False).encode()
    proc = subprocess.run([sys.executable, '-I', str(HERE/'detector.py')], input=data,
                          capture_output=True, timeout=120)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode())
    return {'packet_sha256': digest(data), **json.loads(proc.stdout)}


def without_plain_comments(source):
    tokens = re.compile(r'''/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|//[^\n]*''')
    def mask(match):
        token = match[0]
        if token.startswith('//') and not token.startswith('///'):
            return ' ' * len(token)
        return token
    return tokens.sub(mask, source)


def controls(case_packets):
    output = {}
    for case, packet in case_packets:
        variants = {'remove_plain_line_comments': {
            **packet, 'source': without_plain_comments(packet['source'])
        }}
        if packet['graph']['bindings']:
            variants['remove_graph'] = {**packet, 'graph': {'instances': {}, 'bindings': []}}
        graph = packet['graph']
        for index, (origin, _, _, target) in enumerate(graph['bindings']):
            if graph['instances'][target] != '@deployment_signer':
                continue
            inbound = {src for src, _, _, dst in graph['bindings'] if dst == origin}
            if len(inbound) == 1:
                edges = [edge.copy() for edge in graph['bindings']]
                edges[index][-1] = inbound.pop()
                variants[f'signer_edge_{index}_to_incoming_contract'] = {
                    **packet, 'graph': {**graph, 'bindings': edges}
                }
        for name, variant in variants.items():
            result = analyze(variant)
            output.setdefault(case, {})[name] = {
                'packet_sha256': result['packet_sha256'],
                'guard_count': len(result['reachable_authorization_sites']),
                'evidence': [[e['route'], e['guard_line'], e['verdict']] for e in result['evidence']]
            }
    return output


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--controls', action='store_true')
    cli.add_argument('--check', action='store_true', help='recompute and compare without writing')
    args = cli.parse_args()
    if args.controls:
        output = controls(packets())
        path = HERE / 'controls.json'
    else:
        output = {case: analyze(packet) for case, packet in packets()}
        path = HERE / 'results.json'
    serialized = json.dumps(output, indent=2, ensure_ascii=False) + '\n'
    if args.check:
        if path.read_text() != serialized:
            raise SystemExit(f'Result mismatch: {path.name}')
        print(f'Verified {path.name}')
    else:
        path.write_text(serialized)
