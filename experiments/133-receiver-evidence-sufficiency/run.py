"""Replay exact receipts and optionally submit the remaining frozen primary requests."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent
sys.path.insert(0, str(EXPERIMENTS / '129-post-builder-decider'))
import stage


def run(packet_dir, live):
    api = stage.api
    protocol = api.read(HERE / 'manifest.json')
    for name, digest in protocol['reference_sha256'].items():
        if api.digest((HERE / name).read_bytes()) != digest:
            raise ValueError(f'Changed reference: {name}')
    reference = api.read(EXPERIMENTS / '131-receiver-context-budgets/results.json')['rows']
    archived = EXPERIMENTS / '129-post-builder-decider/online-v1'
    historical = {r['task_id']: r for r in api.read(archived / 'decisions.json')}
    pinned = api.read(archived / 'manifest.json')['artifacts_sha256']
    paths = sorted(packet_dir.glob('*.json'))
    if [p.stem for p in paths] != [r['id'] for r in reference]:
        raise ValueError('Expected exactly the 87 frozen primary tasks')
    receipts = HERE / 'receipts'
    cached, pending = {}, []
    for path, ref in zip(paths, reference, strict=True):
        task = path.stem
        packet = api.read(path)
        _, row = stage.inspect_packet(packet, receipts)
        if (row['task_id'] != task or row['request_sha256'] != ref['variants']['combined']['request_sha256']
                or not row['packet_complete']):
            raise ValueError(f'Packet differs from the verified default build: {task}')
        old = historical[task]
        if old['request_sha256'] != row['request_sha256']:
            pending.append(packet)
            continue
        if old['source'] == 'current':
            filename = 'receipts/' + path.name
            if api.digest((archived / filename).read_bytes()) != pinned[filename]:
                raise ValueError(f'Changed archived receipt: {task}')
        _, bound = stage.inspect_packet(packet, archived / 'receipts')
        if bound['status'] != 'answered' or bound['choice'] != old['choice'] or bound['source'] != old['source']:
            raise ValueError(f'Invalid archived answer: {task}')
        bound['source'] = '129' if bound['source'] == 'current' else '118'
        cached[task] = bound
    if len(pending) != protocol['budget']['max_new_requests']:
        raise ValueError('Unexpected number of changed requests')
    for row in stage.decide(pending, receipts, live):
        if row['source'] == 'current':
            row['source'] = '133'
        cached[row['task_id']] = row
    return [cached[r['id']] for r in reference]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packets', type=Path)
    parser.add_argument('--live', action='store_true')
    args = parser.parse_args()
    print(json.dumps(run(args.packets, args.live), ensure_ascii=False, indent=2))
