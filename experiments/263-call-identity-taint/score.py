"""Project validated operation-level receipts onto the previously frozen development targets."""
import argparse
from collections import Counter
import json
from run import HERE, digest, freeze, jobs, outcome, read, registered, wire_index

REFERENCE = {'path':'experiments/255-call-identity-final-review/scores.json',
             'sha256':'ccedc7e0e742283001a1e33af07177a2e807553b6189c2e10672b6753768f3eb'}


def score():
    tasks = jobs()
    requests = wire_index(tasks, False)
    decisions = {name: outcome(requests[name], facts, docs)
                 for name, (_, facts, docs) in tasks.items()}
    references = registered(REFERENCE)['255']['cases']
    expected = {(case, r['operation'], r['target']) for case, rows in references.items() for r in rows}
    rows = []
    matched = set()
    for name, (_, facts, _) in tasks.items():
        case = name.split('/')[0]
        key = (case, facts['operation'], facts['target'])
        decision = decisions[name]
        if decision['final_verdict'] == 'confirmed' and key in expected:
            matched.add(key)
        receipt = HERE/'receipts'/f'{requests[name]}-taint.json'
        rows.append(dict(task=name, operation=key[1], target=key[2], target_for_input=key in expected,
                         state=decision['state'], verdict=decision['final_verdict'], request_sha256=requests[name],
                         receipt_sha256=digest(receipt.read_bytes()) if receipt.is_file() else None))
    return dict(reference=REFERENCE, tasks=rows, states=dict(Counter(d['state'] for d in decisions.values())),
                verdicts=dict(Counter(d['final_verdict'] for d in decisions.values() if d['final_verdict'])),
                covered_roots=len({key[0] for key in matched}), target_roots=len(references),
                covered_operations=len(matched), target_operations=len(expected))


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--freeze', action='store_true')
    args = cli.parse_args()
    result = score()
    if args.freeze:
        freeze(HERE/'scores.json', (json.dumps(result, ensure_ascii=False,indent=2)+'\n').encode())
    elif result != read(HERE/'scores.json'):
        raise ValueError('score mismatch')
    print({k:v for k,v in result.items() if k not in ('tasks','reference')})
