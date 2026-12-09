"""Compare frozen 258 with the same rules on linked source; default verifies saved results."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def verified(path, digest):
    raw = (ROOT / path).read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f'digest mismatch: {path}')
    return raw


def replay():
    manifest = json.loads((HERE / 'manifest.json').read_bytes())
    (case_id, sample), = manifest['samples'].items()
    loader = runpy.run_path(str(HERE.parent / '254-call-identity-reachability/run.py'))['packets']
    loader.__globals__['HERE'] = HERE
    (sample_id, packet), = loader()
    assert case_id == sample_id
    registry = json.loads(gzip.decompress((ROOT / manifest['registry_snapshot']).read_bytes()))
    case, = (c for c in registry['cases'] if c['case_id'] == case_id)
    config = manifest['compiler_context']
    bundle = config['bundle']
    assert bundle in case['assets']
    contents = json.loads(verified(bundle['path'], bundle['sha256']))['sources']
    assert {p: sha256(v['content'].encode()).hexdigest() for p, v in contents.items()} == config['source_sha256']
    roots = []
    for record, src in zip(case['source_files'], packet['units'], strict=True):
        assert sha256(src.encode()).hexdigest() == sample['sources'][record['path']]
        roots.append(str(Path(record['path']).relative_to(Path(case['directory']) / 'buggy')))
    context = {'roots': roots, 'entry': config['case_entry'].removeprefix('buggy/'),
               'dependencies': {p.removeprefix('buggy/'): v['content'] for p, v in contents.items()}}
    assert len(context['dependencies']) == len(contents)
    analyze = runpy.run_path(str(HERE.parent / '257-airdrop-owner-binding/run.py'))['analyze']
    verified(manifest['detector'], manifest['detector_sha256'])
    control = analyze(ROOT / manifest['detector'], packet)
    previous = manifest['control_results']
    assert control == json.loads(verified(previous['path'], previous['sha256']))['bound']
    linked = analyze(HERE / 'review_with_imports.py', {**packet, 'compiler_context': context})
    return {'control': control, 'linked': linked}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result = replay()
    path = HERE / 'results.json'
    if args.write:
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    elif result != json.loads(path.read_bytes()):
        raise SystemExit('replay mismatch')
    for name, arm in result.items():
        print(name, [(r['target'], r['verdict'], r['reason']) for r in arm['records']])
