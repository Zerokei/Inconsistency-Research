"""Replay the bounded retrieval and judge only the six archived review tasks."""
import argparse
import gzip
import hashlib
import json
import socket
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / '101-creation-evidence-delivery'
ARCHIVE = HERE.parent / '99-initialization-audit/registry-213.json.gz'
sys.path.insert(0, str(BASE))
from trial import api_key, enum

def read(p):
    return json.loads(p.read_text())

def sha(data):
    return hashlib.sha256(data).hexdigest()

def write_once(p, value):
    with p.open('x') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')

def report(source, creation):
    if creation == 'closed' or source == 'protected':
        return 'exclude'
    if source == 'gap':
        return 'retain'
    return 'unresolved'

strings = dict(type='array',items=dict(type='string'))
fields = dict(action=enum('read','finish'), ids=strings, source=enum('gap','protected','unknown'),
              creation=enum('closed','permitted','unknown'), historical=enum('closed','open','unknown'),
              cited=strings, reason=dict(type='string'))
schema = dict(type='object',properties=fields,required=list(fields),additionalProperties=False)

def context(packet, loaded, history, step):
    cards=packet['cards']
    return dict(entry_packet=packet['entry_packet'],
                catalog={i:{k:v for k,v in card.items() if k!='source'} for i,card in cards.items()},
                loaded={i:cards[i]['source'] for i in loaded}, prior_reads=history, reads_left=2-step)

def payload(ctx, prompt, config, answer_schema):
    return dict(model=config['model'],instructions=prompt,input=json.dumps(ctx,ensure_ascii=False),
                reasoning={'effort':config['effort']},tools=[],store=False,max_output_tokens=config['max_output_tokens'],
                text={'format':dict(type='json_schema',name='review',strict=True,schema=answer_schema)})

def encode(value):
    return json.dumps(value,ensure_ascii=False).encode()

def check_base():
    cfg=read(BASE/'manifest.json')
    assert sha(gzip.decompress(ARCHIVE.read_bytes())) == cfg['registry_sha256']
    for name in ('packets.json','oracle.json','prompt.txt','trial.py'):
        assert sha((BASE/name).read_bytes())==cfg['artifacts'][name]
    for name,h in cfg['source_sha256'].items():
        assert sha((HERE.parents[1]/name).read_bytes())==h
    return cfg

def freeze(version):
    cfg=check_base()
    manifest=dict(experiment=102,version=version.name,registry_version=213,
        registry_sha256=cfg['registry_sha256'], parent='101-creation-evidence-delivery',
        packets_sha256=cfg['artifacts']['packets.json'],oracle_sha256=cfg['artifacts']['oracle.json'],
        baseline_sha256=sha((BASE/'matrix.json').read_bytes()),runner_sha256=sha(Path(__file__).read_bytes()),
        prompt_sha256=sha((version/'prompt.txt').read_bytes()),model=cfg['model'],effort=cfg['effort'],
        max_output_tokens=cfg['max_output_tokens'],max_reads=2,
        budget='12 live paired conversations up to 3 turns each. One byte-identical retry only for confirmed pre-turn DNS failure. No semantic retries.',
        objective='Both arms exclude the 3 canonical creation paths and retain the 3 distinct positive findings for their source-level root with historical unknown. Check same-instance evidence for exclusions. Abstentions and missing answers fail. Lens once. TIME excluded.',
        design='Reuse all six archived 101 entry packets and evidence menus. Identical delivery modes and read budgets. Responses supply three independently judged propositions. Deterministic mapping in report(); compare raw reasons and evidence with the original oracle after completion.')
    write_once(version/'manifest.json',manifest)

def call(body, out, loaded, offline):
    key=sha(body)
    if out.exists():
        r=read(out)
        assert r['hash']==key
        if offline or r['status']!='dns_failure':
            return r
        backup=out.with_suffix('.dns.json')
        if backup.exists():
            return r
        out.rename(backup)
    if offline:
        raise FileNotFoundError(out)
    r=dict(hash=key,loaded=list(loaded),status='started')
    write_once(out,r)
    start=time.monotonic()
    try:
        req=urllib.request.Request('https://api.openai.com/v1/responses',data=body,headers={'Authorization':'Bearer '+api_key(),'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=300) as res:
            raw=json.load(res)
        r.update(status=raw['status'],response=raw)
        if raw['status']=='completed':
            msgs=[''.join(v['text'] for v in o['content'] if v['type']=='output_text') for o in raw['output'] if o['type']=='message']
            if len(set(msgs))!=1:
                raise ValueError('missing or conflicting assistant messages')
            r['answer']=json.loads(msgs[0])
    except urllib.error.HTTPError as e:
        r.update(status='http_error',error=e.read(800).decode(errors='replace'),code=e.code)
    except Exception as e:
        r.update(status='dns_failure' if isinstance(getattr(e,'reason',None),socket.gaierror) else 'unknown',error=str(e))
    r['seconds']=round(time.monotonic()-start,2)
    tmp=out.with_suffix('.tmp')
    tmp.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    tmp.replace(out)
    return r

def review(task,version,offline):
    sample,arm=task
    cards=packets[sample]['cards']
    loaded=list(cards) if arm=='attached' else []
    history=[]
    rounds=[]
    for step in range(3):
        ctx=context(packets[sample],loaded,history,step)
        body=encode(payload(ctx,prompt,config,schema))
        name=f'{sample}-{arm}-{step}.json'
        r=call(body,version/'receipts'/name,loaded,offline)
        rounds.append(name)
        assert r['loaded']==loaded
        a=r.get('answer',{})
        if r['status']!='completed':
            break
        msgs=[json.loads(''.join(v['text'] for v in o['content'] if v['type']=='output_text')) for o in r['response']['output'] if o['type']=='message']
        assert msgs and all(msg==a for msg in msgs)
        if not set(a['cited'])<=set(loaded):
            break
        if a['action']=='finish':
            return dict(sample=sample,arm=arm,reads=history,loaded=loaded,receipts=rounds,answer=a,
                        disposition=report(a['source'],a['creation']))
        ids=a['ids']
        if not 1<=len(ids)<=3 or len(set(ids))!=len(ids) or not set(ids)<=set(cards) or step==2:
            break
        history.append(ids)
        loaded.extend(i for i in ids if i not in loaded)
    return dict(sample=sample,arm=arm,reads=history,receipts=rounds,disposition='incomplete')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=['freeze','run','verify'])
    ap.add_argument('version',default='v1',nargs='?')
    ap.add_argument('--first',action='store_true')
    args=ap.parse_args()
    version=HERE/args.version
    if args.action=='freeze':
        freeze(version)
        sys.exit()
    check_base()
    config=read(version/'manifest.json')
    assert sha(Path(__file__).read_bytes())==config['runner_sha256']
    assert sha((BASE/'matrix.json').read_bytes())==config['baseline_sha256']
    assert sha((version/'prompt.txt').read_bytes())==config['prompt_sha256']
    packets=read(BASE/'packets.json')
    prompt=(version/'prompt.txt').read_text()
    tasks=[(s,a) for j,s in enumerate(packets) for a in (('attached','query') if j%2==0 else ('query','attached'))]
    offline=args.action=='verify'
    if not offline:
        (version/'receipts').mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows=list(pool.map(lambda t:review(t,version,offline),tasks[:1] if args.first else tasks))
    for row in rows:
        print(row['sample'],row['arm'],row['disposition'],row.get('answer',{}).get('creation'),flush=True)
    if not args.first and all(r['disposition']!='incomplete' for r in rows):
        path=version/'matrix.json'
        if offline or path.exists():
            assert rows==read(path)
        else:
            write_once(path,rows)
