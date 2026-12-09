"""Single-flight requests with a persistent cost reservation and exact response archive."""
import fcntl
import gzip
import hashlib
import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
import requests

from settings import HERE,PLAN,ROOT,MODEL,ARM,microcost
import math
ARM.mkdir(exist_ok=True)
CACHE = ARM/'receipts'
CACHE.mkdir(exist_ok=True)
DB = ARM/'usage.sqlite'
ENDPOINT = 'https://api.openai.com/v1/responses'
QUOTA = {'insufficient_quota','credit_balance_exhausted','usage_limit_reached','billing_hard_limit_reached',
         'organization_spend_limit_exceeded','project_spend_limit_exceeded','billing_not_active'}


def packed(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_bytes(gzip.compress(json.dumps(obj, ensure_ascii=False).encode(), mtime=0))
    temp.replace(path)


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def init():
    with closing(sqlite3.connect(DB,timeout=60)) as db:
        db.execute('create table if not exists calls (id text primary key, stage text, status text, micro integer, input integer, output integer, cached integer)')
        db.commit()


def response_text(result):
    if result.get('status') != 'completed':
        raise ValueError(str(result.get('incomplete_details') or result.get('error') or result.get('status')))
    text = ''.join(item['text'] for msg in result.get('output',[]) if msg['type']=='message'
                   for item in msg.get('content',[]) if item['type']=='output_text')
    if not text:
        raise ValueError('no output_text')
    return text


def call(stage, prompt, attempt=0):
    model = PLAN['model']
    body = dict(model=model,input=[dict(role='user',content=prompt)],max_output_tokens=PLAN['output_tokens'],store=False)
    if MODEL=='gpt-6-luna':
        body['reasoning']=dict(effort=PLAN['reasoning'])
        body['service_tier']='default'
    key = hashlib.sha256(json.dumps([stage,attempt,body],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    folder = CACHE/key[:2]
    folder.mkdir(exist_ok=True)
    out = folder/(key+'.json.gz')
    locks = Path('/private/tmp/trace268-locks')
    locks.mkdir(exist_ok=True)
    with (locks/key).open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if out.exists():
            return key, response_text(read(out)['response'])
        if (ARM/'provider-stop.json').exists():
            raise RuntimeError('provider billing or authorization stop')
        secret = os.getenv('OPENAI_API_KEY')
        if not secret:
            secret = next((l.partition('=')[2].strip().strip('"').strip("'") for l in (ROOT/'.env').read_text().splitlines()
                          if l.startswith('OPENAI_API_KEY=')),None)
        if not secret:
            raise RuntimeError('no API key')
        reserve = min(128000, len(prompt.encode())+50)*3 + PLAN['output_tokens']*10
        if MODEL=='gpt-6-luna':
            upper=len(prompt.encode())+64
            reserve=math.ceil(microcost(upper,PLAN['output_tokens'],0,upper))
        with closing(sqlite3.connect(DB,timeout=60)) as db:
            db.execute('begin immediate')
            previous = db.execute('select status from calls where id=?',(key,)).fetchone()
            if previous and previous[0]!='not_sent' and previous[0]!='rate_limited':
                raise RuntimeError('previous unconfirmed dispatch '+key)
            charged = db.execute('select coalesce(sum(micro),0) from calls').fetchone()[0]
            if charged+reserve > PLAN['max_new_usd']*1000000:
                raise RuntimeError('budget reservation limit')
            db.execute('insert or replace into calls values(?,?,?,?,0,0,0)',(key,stage,'in_flight',reserve))
            db.commit()
            for retry in range(5):
                try:
                    resp = requests.post(ENDPOINT,headers={'Authorization':'Bearer '+secret},json=body,
                                         timeout=(20,240),allow_redirects=False)
                except requests.ConnectionError as err:
                    if 'Failed to resolve' in str(err):
                        db.execute("update calls set status='not_sent',micro=0 where id=?",(key,));db.commit()
                    raise
                try:
                    result = resp.json()
                except ValueError:
                    raise RuntimeError(f'non-JSON response HTTP {resp.status_code} (dispatch retained)')
                error = (result.get('error') or {}).get('code')
                if resp.status_code==429 and error not in QUOTA:
                    packed(folder/(key+f'.rate{time.time_ns()}.gz'),dict(http=resp.status_code,response=result))
                    if retry<4:
                        time.sleep(min(60,max(2**(retry+1),float(resp.headers.get('retry-after',0) or 0))))
                        continue
                    db.execute("update calls set status='rate_limited',micro=0 where id=?",(key,));db.commit()
                    raise RuntimeError('rate_limited')
                if error in QUOTA or resp.status_code in (401,403):
                    (ARM/'provider-stop.json').write_text(json.dumps(dict(http=resp.status_code,error=error)))
                u=result.get('usage') or {}
                i,o,c=u.get('input_tokens',0),u.get('output_tokens',0),(u.get('input_tokens_details') or {}).get('cached_tokens',0)
                details=u.get('input_tokens_details') or {}
                write=details.get('cache_write_tokens',0) or 0
                cost=math.ceil(microcost(i,o,c,write)) if MODEL=='gpt-6-luna' else round(microcost(i,o,c))
                status=result.get('status') or str(error or resp.status_code)
                packed(out,dict(stage=stage,attempt=attempt,request=body,http=resp.status_code,response=result))
                db.execute('update calls set status=?,micro=?,input=?,output=?,cached=? where id=?',(status,cost,i,o,c,key))
                db.commit()
                return key,response_text(result)
