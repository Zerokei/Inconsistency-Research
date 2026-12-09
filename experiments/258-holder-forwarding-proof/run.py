"""Blind detection first; then compare all records with frozen baselines and score."""
import argparse
import json
from review import HERE, load

previous = load('run257', HERE.parent / '257-airdrop-owner-binding/run.py')
three = load('inputs254', HERE.parent / '254-call-identity-reachability/run.py')


def rebuild():
    case, primary = previous.prepare()
    packets = dict(three.packets())
    packets[case] = primary
    results = {key:previous.analyze(HERE/'review.py',p) for key,p in packets.items()}
    empty = previous.analyze(HERE/'review.py',{**primary,'instances':{},'edges':[]})
    saved = json.loads((previous.HERE/'results.json').read_bytes())
    assert empty == saved['no_binding']
    baseline = json.loads((previous.PREVIOUS/'results.json').read_bytes())
    baseline[case] = saved['owner_only']
    for key, row in results.items():
        assert row['packet_sha256'] == baseline[key]['packet_sha256']
        assert [(r['target'],r['authority_host']) for r in row['records']] == [
            (r['target'],r['authority_host']) for r in baseline[key]['records']]
    return results


def score(result):
    # Matching is done only in the parent, after every anonymous result exists.
    prior = json.loads((previous.PREVIOUS/'scores.json').read_bytes())['255']['cases']
    cases = {}
    extras = {}
    for case, targets in prior.items():
        emitted = {(r.get('operation',r['target']),r['target']) for r in result[case]['records']
                   if r['verdict']=='direct'}
        expected = {(r['operation'],r['target']) for r in targets}
        cases[case] = sorted(emitted & expected)
        extras[case] = sorted(emitted - expected)
    return dict(direct_roots=sum(bool(v) for v in cases.values()), total_roots=len(prior),
                direct_operations=sum(map(len,cases.values())), total_operations=sum(map(len,prior.values())),
                matches=cases, other_direct=extras)


if __name__ == '__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--write',action='store_true')
    args=cli.parse_args()
    result=rebuild()
    for filename, data in [('results.json', result), ('scores.json', score(result))]:
        path = HERE/filename
        serialized = json.dumps(data,ensure_ascii=False,indent=2)+'\n'
        if args.write:
            path.write_text(serialized)
        elif serialized != path.read_text():
            raise SystemExit('Replay mismatch: '+filename)
    for case,output in result.items():
        print(case,[r['target'] for r in output['records'] if r['verdict']=='direct'])
