"""Run frozen 258 on verified anonymous source packets with and without the role edge."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def replay():
    config = json.loads((HERE / 'manifest.json').read_bytes())
    loader = load('load254', HERE.parent / '254-call-identity-reachability/run.py')
    runner = load('runner257', HERE.parent / '257-airdrop-owner-binding/run.py')
    loader.HERE = HERE
    (case, packet), = loader.packets()
    assert len(packet['edges']) == 1 and len(packet['instances']) == 2
    detector = ROOT / config['detector']
    assert hashlib.sha256(detector.read_bytes()).hexdigest() == config['detector_sha256']
    empty = {**packet, 'instances': {}, 'edges': []}
    rows = {name: runner.analyze(detector, p) for name, p in [('control', empty), ('bound', packet)]}
    baseline = json.loads((detector.parent / 'results.json').read_bytes())[case]
    assert rows['control'] == baseline
    return rows


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--write', action='store_true')
    args = cli.parse_args()
    results = replay()
    path = HERE / 'results.json'
    if args.write:
        path.write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n')
    elif results != json.loads(path.read_bytes()):
        raise SystemExit('replay mismatch')
    for arm, data in results.items():
        print(arm, [(r['target'], r['binding'][0], r['verdict']) for r in data['records']])
