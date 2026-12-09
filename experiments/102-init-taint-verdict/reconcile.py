"""Second opinion only for locally supported but unresolved initialization decisions."""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from audit import BASE, HERE, call, context, encode, enum, payload, read, sha, strings, write_once, check_base
from trial import schema as old_schema

V=HERE/'v3'
fields=dict(source=enum('established','unknown','refuted'),
            pending=enum('exposure_only','material_source_uncertainty','closure_shown'),
            historical=enum('open','closed','unknown'),cited=strings,evidence=dict(type='string'))
schema=dict(type='object',properties=fields,required=list(fields),additionalProperties=False)

def base_context(sample,arm):
    packet=packets[sample]
    cards=packet['cards']
    loaded=list(cards) if arm=='attached' else []
    reads=[]
    for step in range(3):
        name=f'{sample}-{arm}-{step}.json'
        path=next(f for d in ('identical-messages','idempotent','receipts') if (f:=BASE/d/name).exists())
        r=read(path)
        ctx=context(packet,loaded,reads,step)
        check=sha(encode(payload(ctx,old_prompt,config,old_schema)))
        assert check==r['hash'] and r['loaded']==loaded
        a=r['answer']
        raw=r.get('response') or read(BASE/'receipts'/name)['response']
        msgs=[json.loads(''.join(v['text'] for v in o['content'] if v['type']=='output_text')) for o in raw['output'] if o['type']=='message']
        assert msgs and all(msg==a for msg in msgs)
        if a['action']=='finish':
            assert set(a['cited'])<=set(loaded)
            return ctx,a,str(path.relative_to(BASE)),sha(path.read_bytes())
        reads.append(a['ids'])
        loaded.extend(i for i in a['ids'] if i not in loaded)
    raise ValueError('baseline had no final decision')

def dispatch(task):
    s,arm=task
    ctx,previous,path,prior_hash=base_context(s,arm)
    item=dict(sample=s,arm=arm,previous=previous['path'],initial_receipt=path,initial_sha256=prior_hash)
    if not (previous['path']=='unresolved' and previous['local']=='gap'):
        return dict(item,disposition=previous['path'],historical=previous['historical'],reason=previous['reason'])
    data={'source_context':ctx,'initial_answer':previous}
    body=encode(payload(data,prompt,config,schema))
    name=f'{s}-{arm}.json'
    receipt=call(body,V/'receipts'/name,list(ctx['loaded']),args.action=='verify')
    a=receipt.get('answer',{})
    if receipt['status']!='completed' or not set(a['cited'])<=set(ctx['loaded']):
        return dict(item,disposition='incomplete',receipt=name)
    msgs=[json.loads(''.join(v['text'] for v in o['content'] if v['type']=='output_text')) for o in receipt['response']['output'] if o['type']=='message']
    assert msgs and all(msg==a for msg in msgs)
    verdict='unresolved'
    if a['source']=='established' and a['pending']=='exposure_only':
        verdict='retain'
    elif a['source']=='refuted' or a['pending']=='closure_shown':
        verdict='exclude'
    return dict(item,disposition=verdict,historical=a['historical'],receipt=name,assessment=a,reason=a['evidence'])

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=('freeze','run','verify'))
    args=parser.parse_args()
    config=check_base()
    packets=read(BASE/'packets.json')
    old_prompt=(BASE/'prompt.txt').read_text()
    prompt=(V/'prompt.txt').read_text()
    tasks=[(s,a) for s in packets for a in ('attached','query')]
    locks={path.name:sha(path.read_bytes()) for path in (HERE/'reconcile.py',HERE/'audit.py',V/'prompt.txt')}
    initial={s+'-'+a:base_context(s,a)[3] for s,a in tasks}
    manifest=dict(experiment=102,version='v3',registry_version=213,registry_sha256=config['registry_sha256'],
        parent_manifest_sha256=sha((BASE/'manifest.json').read_bytes()),initial=initial,files=locks,
        budget='Reuse the 12 frozen first-stage answers. One new review per unresolved & gap, exactly four eligible, one pre-turn DNS retry only.',
        scoring='Same six paired mechanisms and identical root/evidence criteria as 101 and 102/v1. Original retained/excluded decisions inherited; compare only changed decisions as new judgments.',
        runtime='gpt-6-luna/high, max_output_tokens 10000. No additional evidence retrieval. No oracle or adjudication sent.')
    if args.action=='freeze':
        write_once(V/'manifest.json',manifest)
    else:
        assert read(V/'manifest.json')==manifest
        if args.action=='run':
            (V/'receipts').mkdir(exist_ok=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(dispatch,tasks))
        if args.action=='verify' or (V/'matrix.json').exists():
            assert read(V/'matrix.json')==results
        else:
            write_once(V/'matrix.json',results)
        print([(r['sample'],r['arm'],r['disposition']) for r in results])
