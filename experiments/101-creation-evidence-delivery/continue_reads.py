"""Continue previously interrupted conversations. Read-only operations are idempotent."""
import hashlib
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from trial import HERE, api_key, digest, read, schema

m=read(HERE/'manifest.json')
assert all(digest(HERE/k)==v for k,v in m['artifacts'].items())
prompt=(HERE/'prompt.txt').read_text()
packets=read(HERE/'packets.json')
dest=HERE/'idempotent'
original=HERE/'receipts'

def extend(pair):
    s,arm=pair
    packet=packets[s]
    cards=packet['cards']
    loaded=list(cards) if arm=='attached' else []
    history=[]
    for step in range(3):
        name=f'{s}-{arm}-{step}.json'
        ctx=dict(entry_packet=packet['entry_packet'],catalog={i:{k:v for k,v in c.items() if k!='source'} for i,c in cards.items()},loaded={i:cards[i]['source'] for i in loaded},prior_reads=history,reads_left=2-step)
        payload=dict(model=m['model'],instructions=prompt,input=json.dumps(ctx,ensure_ascii=False),reasoning={'effort':m['effort']},tools=[],store=False,max_output_tokens=m['max_output_tokens'],text={'format':dict(type='json_schema',name='review',strict=True,schema=schema)})
        body=json.dumps(payload,ensure_ascii=False).encode()
        key=hashlib.sha256(body).hexdigest()
        frozen=original/name
        receipt_file=dest/name
        if frozen.exists() or receipt_file.exists():
            rec=read(frozen if frozen.exists() else receipt_file)
            assert rec['hash']==key
        else:
            assert step>0 and history and any(i in prior_loaded for i in history[-1])
            rec=dict(hash=key,status='started',loaded=list(loaded))
            with receipt_file.open('x') as f:
                json.dump(rec,f)
            t=time.monotonic()
            try:
                req=urllib.request.Request('https://api.openai.com/v1/responses',data=body,headers={'Authorization':'Bearer '+api_key(),'Content-Type':'application/json'})
                with urllib.request.urlopen(req,timeout=300) as res:
                    raw=json.load(res)
                rec.update(response=raw,status=raw['status'])
                if raw['status']=='completed':
                    rec['answer']=json.loads(''.join(v['text'] for item in raw['output'] for v in item.get('content',[]) if v['type']=='output_text'))
            except Exception as exc:
                rec.update(status='unknown',error=str(exc))
            rec['seconds']=round(time.monotonic()-t,2)
            tmp=receipt_file.with_suffix('.tmp')
            tmp.write_text(json.dumps(rec,ensure_ascii=False,indent=2)+'\n')
            tmp.replace(receipt_file)
            print(name,rec['status'],flush=True)
        if rec['status']!='completed' or rec['answer']['action']=='finish':
            return
        ids=rec['answer']['ids']
        if not 1<=len(ids)<=3 or len(ids)!=len(set(ids)) or any(i not in cards for i in ids):
            return
        prior_loaded=list(loaded)
        loaded.extend(i for i in ids if i not in loaded)
        history.append(ids)

if __name__=='__main__':
    dest.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as p:
        list(p.map(extend,[(s,a) for s in packets for a in ('attached','query')]))
