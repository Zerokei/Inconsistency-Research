"""Rerun the frozen detector on three neutral configurations. Default is read-only."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREVIOUS = HERE.parent / '255-call-identity-final-review'


def prepare():
    # The original preparer takes its snapshot and selected source hashes from HERE.
    loader = importlib.util.spec_from_file_location(
        'packet_loader', HERE.parent / '254-call-identity-reachability/run.py'
    )
    module = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(module)
    module.HERE = HERE
    (sample,) = module.packets()
    return sample


def analyze(detector, packet):
    payload = json.dumps(packet).encode()
    output = subprocess.check_output(
        [sys.executable, '-I', str(detector)], input=payload, timeout=180
    )
    return {'packet_sha256': hashlib.sha256(payload).hexdigest(), **json.loads(output)}


def replay():
    manifest = json.loads((HERE / 'manifest.json').read_bytes())
    detector = ROOT / manifest['detector']
    assert hashlib.sha256(detector.read_bytes()).hexdigest() == manifest['detector_sha256']
    case_id, primary = prepare()
    empty = {**primary, 'edges': [], 'instances': {}}
    owner_edge, = primary['edges']
    airdrop, _, _, nft = owner_edge
    assert owner_edge == [airdrop, 'Ownable', '_owner', nft]
    assert (primary['instances'][airdrop], primary['instances'][nft]) == ('Airdrop', 'TraitForgeNft')
    # Diagnostic only: the receiver set separately by the script at line 47.
    receiver = [nft, 'TraitForgeNft', 'airdropContract', airdrop]
    both = {**primary, 'edges': [owner_edge, receiver]}
    inputs = {'no_binding': empty, 'owner_only': primary, 'owner_and_receiver_diagnostic': both}
    results = {key: analyze(detector, packet) for key, packet in inputs.items()}
    baseline = json.loads((PREVIOUS / 'results.json').read_bytes())[case_id]
    assert results['no_binding'] == baseline, 'The no-binding control differs from experiment 255'
    return results


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--write', action='store_true')
    args = cli.parse_args()
    result = replay()
    path = HERE / 'results.json'
    if args.write:
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    elif result != json.loads(path.read_bytes()):
        raise SystemExit('Replay mismatch')
    print({key: [r['verdict'] for r in value['records']] for key, value in result.items()})
