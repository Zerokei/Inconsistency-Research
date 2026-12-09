"""Rebuild with --write, otherwise compare source-only execution with the saved receipts."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / '241-authorization-false-rejection'
sys.path.insert(0, str(BASE))
from run import packets, digest


def analyze(packet):
    data = json.dumps(packet, ensure_ascii=False).encode()
    output = subprocess.run([sys.executable, '-I', str(HERE/'continuation.py')], input=data,
                            stdout=subprocess.PIPE, check=True, timeout=120)
    return {'packet_sha256': digest(data), **json.loads(output.stdout)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    results = {case: analyze(packet) for case, packet in packets()}
    encoded = json.dumps(results, indent=2, ensure_ascii=False) + '\n'
    path = HERE / 'results.json'
    if args.write:
        path.write_text(encoded)
    elif path.read_text() != encoded:
        raise SystemExit('Replay mismatch')
    else:
        print('Replay verified')
