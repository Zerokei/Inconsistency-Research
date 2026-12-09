"""Offline packet preparation and replay. No labels or file names enter the detector."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sha = lambda data: hashlib.sha256(data).hexdigest()


def packets():
    manifest = json.loads((HERE / 'manifest.json').read_bytes())
    data = gzip.decompress((ROOT / manifest['registry_snapshot']).read_bytes())
    assert sha(data) == manifest['registry_sha256']
    registry = {c['case_id']: c for c in json.loads(data)['cases']}
    for case_id, inputs in manifest['samples'].items():
        case = registry[case_id]
        units = {}
        for f in case['source_files']:
            path = Path(f['path'])
            assert path.is_relative_to(Path(case['directory']) / 'buggy') and path.suffix == '.sol'
            assert f.get('target_scope') is None
            content = (ROOT / path).read_bytes()
            assert sha(content) == f['sha256'] == inputs['sources'][str(path)]
            units.setdefault(sha(content), content.decode())
        assert len(inputs['sources']) == len(case['source_files'])
        instances, edges = {}, []
        if inputs['binding']:
            path, digest = inputs['binding']
            assert any(a['path'] == path and a['sha256'] == digest for a in case['assets'])
            data = (ROOT / path).read_bytes()
            assert sha(data) == digest
            graph = json.loads(data)
            assert graph['schema_version'] == 1
            aliases = {key: f'I{i}' for i, key in enumerate(graph['instances'])}
            def check_unit(path):
                assert str(Path(case['directory']) / path) in inputs['sources']
            for key, node in graph['instances'].items():
                if 'source_unit' in node:
                    check_unit(node['source_unit'])
                instances[aliases[key]] = node.get('contract', '@account')
            for edge in graph['bindings']:
                field = edge['field']
                check_unit(field['source_unit'])
                edges.append([aliases[edge['from_instance']], field['declaring_contract'],
                              field['name'], aliases[edge['to_instance']]])
        yield case_id, {'units': list(units.values()), 'instances': instances, 'edges': edges}


def analyze(packet):
    data = json.dumps(packet).encode()
    result = subprocess.run([sys.executable, '-I', str(HERE / 'detector.py')], input=data,
                            stdout=subprocess.PIPE, check=True, timeout=180)
    return {'packet_sha256': sha(data), **json.loads(result.stdout)}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--write', action='store_true')
    args = cli.parse_args()
    output = {case: analyze(packet) for case, packet in packets()}
    path = HERE / 'results.json'
    if args.write:
        path.write_text(json.dumps(output, indent=2, ensure_ascii=False) + '\n')
    elif output != json.loads(path.read_bytes()):
        raise SystemExit('Replay mismatch')
    else:
        print('Three frozen packets verified')
