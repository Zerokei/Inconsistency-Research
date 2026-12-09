"""Join model choices with the frozen review only after inference."""
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes())


def summarize(rows):
    experiment = HERE.parent
    ref = read(experiment / '131-receiver-context-budgets/results.json')['rows']
    if [(r['task_id'], r['request_sha256']) for r in rows] != [
            (r['id'], r['variants']['combined']['request_sha256']) for r in ref]:
        raise ValueError('Unexpected primary request identities')
    reviews = {r['id']: r for i in range(1, 5)
               for r in read(experiment / f'127-receiver-manual-audit/batch-{i}.json')}
    known = {r['task_id'] for r in read(experiment / '120-source-authorization-address-relation/development-evaluation.json')['findings']}
    choices, sources, usage, status = Counter(), Counter(), Counter(), Counter()
    by_group = {g: Counter() for g in ('exclude', 'conditional', 'retain', 'development_gt')}
    for row in rows:
        task = row['task_id']
        group = 'development_gt' if task in known else reviews[task]['decision']
        status[row['status']] += 1
        if row['status'] == 'answered':
            choice = row['choice']
            sources[row['source']] += 1
            choices[choice] += 1
            if row['source'] == '133':
                for metric in ('input_tokens', 'output_tokens', 'cost'):
                    usage[metric] += row['usage'][metric]
        else:
            choice = 'unanswered'
        by_group[group][choice] += 1
    return {'registry_version': 235, 'primary': len(rows), 'complete': sum(r['packet_complete'] for r in rows),
            'status': status, 'choices': {c: choices[c] for c in ('insufficient', 'concern', 'compliant', 'out_of_scope')},
            'answer_sources': sources, 'new_usage': usage, 'by_frozen_review': by_group}


if __name__ == '__main__':
    rows = read(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / 'decisions.json')
    print(json.dumps(summarize(rows), ensure_ascii=False, indent=2))
