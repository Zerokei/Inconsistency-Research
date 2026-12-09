"""Paired, closed-corpus evaluation of the frozen two-stage verdict."""
import argparse
import gzip
import json
import socket
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'99-initialization-audit'
FIRST=HERE.parent/'101-creation-evidence-delivery'
SECOND=HERE.parent/'102-init-taint-verdict'
sys.path.insert(0,str(SECOND))
from audit import api_key, context, encode, payload, read, sha, write_once
from reconcile import schema as review_schema
from trial import schema as first_schema

def digest(p):
    return sha(p.read_bytes())

def freeze():
    registry=gzip.decompress((OLD/'registry-213.json.gz').read_bytes())
    original=read(OLD/'manifest.json')
    assert sha(registry)==original['registry_sha256']
    artifacts=[OLD/'syntax-fix'/n for n in ('inputs.json','entries.json','scope.json','build.cjs')]
    artifacts += [OLD/n for n in ('oracle.json','matrix.json','primary-review.json','scores.json')]
    artifacts += [FIRST/'prompt.txt', FIRST/'trial.py', SECOND/'reconcile.py',SECOND/'audit.py',SECOND/'v3/prompt.txt',HERE/'replay.py',HERE/'rebuild.cjs']
    for u in read(OLD/'syntax-fix/scope.json')['units']:
        assert all(digest(HERE.parents[1]/p)==u['sha'] for p in u['paths'])
    cfg=dict(experiment=103,registry_version=213,registry_sha256=sha(registry),model='gpt-6-luna',effort='high',max_output_tokens=10000,
       selection='All 119 tasks / 116 entries from Exp99, all 100 registered projects including projects with no candidates. Preserve original automatically built packets, no curated creation cards or transaction evidence. TIME counts on source layer only.',
       design='Direct attachment of complete original packet; no additional cards or read rounds. Compare identical first-stage answers before and after v3. Unique API final_answer message used when explicitly tagged; unrelated commentary is not a verdict. No semantic retries.',
       budget='119 initial calls, up to 119 conditional second calls, 8 workers; repeat once only when confirmed DNS failed before turn.',
       scoring='Exp99 registry 213 finding identities and accepted source evidence. Review each alarm for matching root. Group equivalent claims by case and root, including frozen primary-review decisions. Abstention/incomplete is not a report, missed GT counts in recall. New unverified roots tracked separately and count against closed-reference precision.',
       artifacts={str(p.relative_to(HERE.parent)):digest(p) for p in artifacts})
    write_once(HERE/'manifest.json',cfg)

def unpack(raw):
    messages=[o for o in raw['output'] if o['type']=='message']
    final=[o for o in messages if o.get('phase')=='final_answer']
    texts=[''.join(c['text'] for c in o['content'] if c['type']=='output_text') for o in final or messages]
    if len(set(texts))!=1:
        raise ValueError('Missing or conflicting final messages')
    return json.loads(texts[0])

def request(key, stage, body, offline):
    path=HERE/'receipts'/f'{key}-{stage}.json'
    h=sha(body)
    if path.exists():
        rec=read(path)
        assert h==rec['request_sha256']
        if offline or rec['status']!='dns_failure':
            if rec['status']=='completed':
                assert unpack(rec['response'])==rec['answer']
            return rec
        archive=path.with_suffix('.dns.json')
        if archive.exists():
            return rec
        path.rename(archive)
    if offline:
        raise FileNotFoundError(path)
    rec=dict(request_sha256=h,status='started')
    write_once(path,rec)
    start=time.monotonic()
    try:
        req=urllib.request.Request('https://api.openai.com/v1/responses',data=body,headers={'Authorization':'Bearer '+api_key(),'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=360) as response:
            raw=json.load(response)
        rec.update(response=raw,status=raw['status'])
        if raw['status']=='completed':
            rec['answer']=unpack(raw)
    except urllib.error.HTTPError as e:
        rec.update(status='http_error',code=e.code,error=e.read(700).decode(errors='replace'))
    except Exception as e:
        rec.update(status='dns_failure' if isinstance(getattr(e,'reason',None),socket.gaierror) else 'unknown',error=str(e))
    rec['seconds']=round(time.monotonic()-start,2)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(rec,ensure_ascii=False)+'\n')
    tmp.replace(path)
    return rec

def review(task):
    key,entry=task
    ctx=context(dict(entry_packet=entry,cards={}),[],[],2)
    a=request(key,'first',encode(payload(ctx,p1,cfg,first_schema)),offline).get('answer',{})
    valid=a.get('action')=='finish' and a.get('path') in ('exclude','retain','unresolved') and not a['cited']
    before=a['path'] if valid else 'incomplete'
    row=dict(task=key,first=before,final=before,reason=a.get('reason',''),historical=a.get('historical','unknown'),routed=False)
    if before=='unresolved' and a['local']=='gap':
        row['routed']=True
        b=request(key,'review',encode(payload(dict(source_context=ctx,initial_answer=a),p2,cfg,review_schema)),offline).get('answer',{})
        if not b or b['cited']:
            row['final']='incomplete'
        elif b['source']=='established' and b['pending']=='exposure_only':
            row['final']='retain'
        elif b['source']=='refuted' or b['pending']=='closure_shown':
            row['final']='exclude'
        row.update(reason=b.get('evidence',''),historical=b.get('historical','unknown'))
    return row

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=['freeze','run','verify'])
    ap.add_argument('--first',action='store_true')
    args=ap.parse_args()
    if args.action=='freeze':
        freeze()
        sys.exit()
    cfg=read(HERE/'manifest.json')
    assert all(digest(HERE.parent/name)==d for name,d in cfg['artifacts'].items())
    packets=read(OLD/'syntax-fix/inputs.json')
    assert len(packets)==119
    p1=(FIRST/'prompt.txt').read_text()
    p2=(SECOND/'v3/prompt.txt').read_text()
    offline=args.action=='verify'
    if not offline:
        (HERE/'receipts').mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows=list(pool.map(review,list(packets.items())[:1] if args.first else packets.items()))
    if not args.first:
        path=HERE/'results.json'
        if offline or path.exists():
            assert rows==read(path)
        else:
            write_once(path,rows)
    from collections import Counter
    print(Counter(r['first'] for r in rows),Counter(r['final'] for r in rows),sum(r['routed'] for r in rows))
