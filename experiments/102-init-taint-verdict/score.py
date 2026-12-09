"""Recompute the three revisions including failed conversations, without inference."""
import argparse
from collections import Counter
import audit
from audit import BASE, HERE, read, sha, write_once

def all_rows(ver):
    if ver=='v3':
        return read(HERE/ver/'matrix.json')
    path=HERE/ver
    audit.config=read(path/'manifest.json')
    assert sha((HERE/'audit.py').read_bytes())==audit.config['runner_sha256']
    audit.prompt=(path/'prompt.txt').read_text()
    assert sha(audit.prompt.encode())==audit.config['prompt_sha256']
    audit.packets=read(BASE/'packets.json')
    return [audit.review((s,a),path,True) for s in audit.packets for a in ('attached','query')]

def summarize():
    oracle=read(BASE/'oracle.json')
    results={}
    for version in ('v1','v2','v3'):
        counts={arm:Counter() for arm in ('attached','query')}
        trace={}
        for r in all_rows(version):
            sample,arm=r['sample'],r['arm']
            expected=oracle[sample]['expected']
            v=r['disposition']
            c=counts[arm]
            c['entries']+=1
            c['incomplete']+=v=='incomplete'
            c['TP']+=expected==v=='retain'
            c['FN']+=expected=='retain' and v!='retain'
            c['FP']+=expected=='exclude' and v=='retain'
            c['excluded_controls']+=v==expected=='exclude'
            c['historical_unknown']+=(r.get('answer',{}).get('historical') or r.get('historical'))=='unknown'
            trace[f'{sample}-{arm}']=v
            if version=='v3' and 'receipt' in r:
                raw=read(HERE/version/'receipts'/r['receipt'])
                assert r['assessment']['source']=='established' and r['assessment']['pending']=='exposure_only'
                assert set(oracle[sample]['evidence'])<=set(r['assessment']['cited'])
                usage=raw['response']['usage']
                c['additional_calls']+=1
                c['additional_input_tokens']+=usage['input_tokens']
                c['additional_output_tokens']+=usage['output_tokens']
        results[version]=dict(arms=counts,decisions=trace)
    return results

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--save',action='store_true')
    args=cli.parse_args()
    result=summarize()
    if args.save:
        write_once(HERE/'scores.json',result)
    assert read(HERE/'scores.json')==result
    print({k:v['arms'] for k,v in result.items()})
