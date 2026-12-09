"""Read-only replay of hashes, evidence deliveries and final dispositions."""
import hashlib
import json
from collections import Counter
from freeze import HERE, ROOT, OLD, digest, read
from trial import schema

def verify():
    m=read(HERE/'manifest.json')
    oracle=read(HERE/'oracle.json')
    packets=read(HERE/'packets.json')
    assert digest(ROOT/'datasets/manifest.json')==m['registry_sha256']
    assert digest(OLD/'inputs.json')==m['parent_inputs_sha256']
    for src,h in m['source_sha256'].items():
        assert digest(ROOT/src)==h
    for src,h in m['artifacts'].items():
        assert digest(HERE/src)==h
    for runner,manifest,field in [('continue_reads.py','continuation-manifest.json','runner_sha256'),('continue_duplicate.py','message-recovery-manifest.json','runner')]:
        assert digest(HERE/runner)==read(HERE/manifest)[field]
    result={}
    for sample,packet in packets.items():
        result[sample]={}
        cards=packet['cards']
        for arm in ('attached','query'):
            loaded=list(cards) if arm=='attached' else []
            history=[]
            usage=Counter()
            stages=[]
            final=None
            first=None
            for step in range(3):
                name=f'{sample}-{arm}-{step}.json'
                original=HERE/'receipts'/name
                candidates=[HERE/f/name for f in ('identical-messages','idempotent','receipts')]
                receipt=next((f for f in candidates if f.exists()),None)
                if receipt is None:
                    break
                r=read(receipt)
                if 'original_receipt_sha256' in r:
                    assert r['original_receipt_sha256']==digest(original)
                raw=r.get('response') or read(original)['response']
                ctx=dict(entry_packet=packet['entry_packet'],catalog={i:{k:v for k,v in c.items() if k!='source'} for i,c in cards.items()},loaded={i:cards[i]['source'] for i in loaded},prior_reads=history,reads_left=2-step)
                body=dict(model=m['model'],instructions=(HERE/'prompt.txt').read_text(),input=json.dumps(ctx,ensure_ascii=False),reasoning={'effort':m['effort']},tools=[],store=False,max_output_tokens=m['max_output_tokens'],text={'format':dict(type='json_schema',name='review',strict=True,schema=schema)})
                assert hashlib.sha256(json.dumps(body,ensure_ascii=False).encode()).hexdigest()==r['hash']
                assert r['status']=='completed' and r['loaded']==loaded
                a=r['answer']
                messages=[''.join(c['text'] for c in o['content'] if c['type']=='output_text') for o in raw['output'] if o['type']=='message']
                assert all(json.loads(msg)==a for msg in messages) and messages
                assert set(a['cited'])<=set(loaded)
                stages.append(str(receipt.relative_to(HERE)))
                usage.update({k:raw['usage'][k] for k in ('input_tokens','output_tokens')})
                if first is None:
                    first=a['action']
                if a['action']=='finish':
                    final=a
                    break
                history.append(a['ids'])
                loaded.extend(i for i in a['ids'] if i not in loaded)
            assert final, (sample,arm)
            result[sample][arm]=dict(first_action=first,reads=history,receipts=stages,usage=dict(usage),expected=oracle[sample]['expected'],final=final['path'],local=final['local'],historical=final['historical'],sufficient=set(oracle[sample]['evidence'])<=set(loaded),cited_required=set(oracle[sample]['evidence'])<=set(final['cited']),reason=final['reason'])
    return result

if __name__=='__main__':
    result=verify()
    assert result==read(HERE/'matrix.json')
    print('Verified 12 conversations, request and artifact hashes, citations and receipts.')
