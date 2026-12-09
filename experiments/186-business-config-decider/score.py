"""Local evaluation only. Match the frozen business roots to the exact queue entries."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from prepare import HERE, encoded, read
from run import api


def references(cohort):
    old = read(HERE.parent / '183-business-config-corpus/adjudications.json')
    refs = {k: {'root':str(r['root']),'origin':'183'} for k,r in old.items()
            if r['verdict'] == 'TP' and k in cohort}
    assert len(refs) == 16
    for r in read(HERE.parent / '184-external-call-target/gt-review.json'):
        if r['scope'] == 'business':
            assert r['key'] not in refs
            refs[r['key']] = {'root':r['root'], 'origin':'184'}
    for root,host in [('19','StableCoinVault'),('40','MintableAutoCompundRelockBonus')]:
        key, = [k for k,r in cohort.items() if r['instance'] == host and r['entry'] == 'initialize']
        assert key not in refs
        refs[key] = {'root':root,'origin':'185'}
    assert len({r['root'] for r in refs.values()}) == len(refs) == 22
    assert all(cohort[k]['group'] == 'unproven' for k in refs)
    return refs


def evaluate():
    cohort = read(HERE / 'cohort.json')
    refs = references(cohort)
    outcomes = {}
    counts = {g:Counter() for g in ('gated','unproven')}
    usage = Counter()
    for key,row in cohort.items():
        group = row['group']
        if group not in counts:
            continue
        path = HERE / 'receipts' / (key + '.json')
        receipt = read(path) if path.exists() else {'status':'not_dispatched'}
        item = {**row, 'status':receipt['status'], 'route':'pending'}
        if path.exists():
            assert key == receipt['key'] and receipt['request_sha256'] == row['request_sha256']
            item['receipt_sha256'] = sha256(path.read_bytes()).hexdigest()
        if receipt['status'] == 'answered':
            body = receipt['response']
            ans = api.validated_answer(body,read(HERE / 'manifest.json')['response_version'])
            item.update(choice=ans['choice'],confidence=ans.get('confidence'),route='defer' if ans['choice'] in ('compliant','out_of_scope') else 'retain')
            counts[group][ans['choice']] += 1
            for metric in ('input_tokens','output_tokens','cost'):
                usage[metric] += body['usage'][metric]
        counts[group][item['route']] += 1
        if key in refs:
            item['reference'] = refs[key]
            counts[group]['gt_'+item['route']] += 1
        outcomes[key] = item
    return {'registry_version':237, 'groups':counts,'usage':usage,'entries':outcomes}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--save',action='store_true')
    args = p.parse_args()
    res = evaluate()
    print(res['groups'])
    if args.save:
        (HERE / 'results.json').write_bytes(encoded(res))
    print('GT deferred:',[r['reference']['root'] for r in res['entries'].values() if r.get('reference') and r['route'] == 'defer'])
