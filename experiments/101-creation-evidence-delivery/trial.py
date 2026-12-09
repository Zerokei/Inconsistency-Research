import argparse
import hashlib
import json
import socket
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from freeze import HERE, digest, read

sys.path.insert(0, str(HERE.parent/'82-external-identity-taint'))
from run import api_key

def enum(*values):
    return {'type':'string','enum':list(values)}

array = {'type':'array','items':{'type':'string'}}
fields = dict(action=enum('read','finish'),ids=array,local=enum('gap','protected','unknown'),path=enum('exclude','retain','unresolved','unknown'),historical=enum('unknown','open','closed'),cited=array,reason={'type':'string'})
schema = dict(type='object',properties=fields,required=list(fields),additionalProperties=False)

def run(task):
    sample,arm = task
    packet = packets[sample]
    cards = packet['cards']
    loaded = list(cards) if arm=='attached' else []
    history = []
    for step in range(3):
        context = dict(entry_packet=packet['entry_packet'],catalog={i:{k:v for k,v in item.items() if k!='source'} for i,item in cards.items()},loaded={i:cards[i]['source'] for i in loaded},prior_reads=history,reads_left=2-step)
        payload = dict(model=m['model'],instructions=prompt,input=json.dumps(context,ensure_ascii=False),reasoning={'effort':m['effort']},tools=[],store=False,max_output_tokens=m['max_output_tokens'],text={'format':dict(type='json_schema',name='review',strict=True,schema=schema)})
        body = json.dumps(payload,ensure_ascii=False).encode()
        key = hashlib.sha256(body).hexdigest()
        out = dest/f'{sample}-{arm}-{step}.json'
        if out.exists():
            receipt = read(out)
            assert receipt['hash']==key
            if receipt['status']=='dns_failure' and args.retry_dns:
                backup = out.with_suffix('.dns.json')
                if backup.exists():
                    return
                out.rename(backup)
            elif receipt['status']!='completed':
                return
        if not out.exists():
            def persist():
                tmp=out.with_suffix('.tmp')
                tmp.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
                tmp.replace(out)
            receipt=dict(hash=key,status='started',loaded=list(loaded))
            with out.open('x') as f:
                json.dump(receipt,f)
            start=time.monotonic()
            try:
                request=urllib.request.Request('https://api.openai.com/v1/responses',data=body,headers={'Authorization':'Bearer '+api_key(),'Content-Type':'application/json'})
                with urllib.request.urlopen(request,timeout=300) as response:
                    raw=json.load(response)
                receipt.update(response=raw,status=raw['status'])
                if raw['status']=='completed':
                    msg=''.join(x['text'] for item in raw['output'] for x in item.get('content',[]) if x['type']=='output_text')
                    receipt['answer']=json.loads(msg)
            except urllib.error.HTTPError as exc:
                receipt.update(status='http_error',http=exc.code,error=exc.read(800).decode(errors='replace'))
            except Exception as exc:
                status='dns_failure' if isinstance(getattr(exc,'reason',None),socket.gaierror) else 'unknown'
                receipt.update(status=status,error=str(exc))
            receipt['seconds']=round(time.monotonic()-start,2)
            persist()
        print(sample,arm,step,receipt['status'],receipt.get('answer',{}).get('action'),flush=True)
        if receipt['status']!='completed':
            return
        answer=receipt['answer']
        if answer['action']=='finish':
            return
        ids=answer['ids']
        if step==2 or not 1<=len(ids)<=3 or len(set(ids))!=len(ids) or any(i not in cards or i in loaded for i in ids):
            return
        loaded.extend(ids)
        history.append(ids)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--first',action='store_true')
    parser.add_argument('--retry-dns',action='store_true')
    args=parser.parse_args()
    m=read(HERE/'manifest.json')
    assert all(digest(HERE/name)==h for name,h in m['artifacts'].items())
    packets=read(HERE/'packets.json')
    prompt=(HERE/'prompt.txt').read_text()
    dest=HERE/'receipts'
    dest.mkdir(exist_ok=True)
    tasks=[(s,arm) for j,s in enumerate(packets) for arm in (('attached','query') if j%2==0 else ('query','attached'))]
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(run,tasks[:1] if args.first else tasks))
