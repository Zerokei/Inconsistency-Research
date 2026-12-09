"""Submit locked source-only packets independently and validate both model receipts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import gzip
import importlib.util
import json
import os
import time

import httpx
from dotenv import dotenv_values
from prepare import HERE, EXP, ROOT, encoded, freeze, sha

spec=importlib.util.spec_from_file_location('decisions',EXP/'118-source-authorization-screening/decider.py')
api=importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)
import sys
sys.path.insert(0,str(EXP/'200-taint-orphan-recovery'))
from recovery import submit
from retry import save

VERSION='perplexity/pplx-decider-v1.3-20261112'
MODEL='gpt-6-luna'
CHOICES={'concern':'源码提示至少一项增记缺乏与权限或对价归属相符的依据，保留。',
         'insufficient':'独立政策、可达性、额度或对象绑定不足，保留。',
         'compliant':'所有增记有与同一账本、主体和数额匹配的依据，可暂缓。',
         'out_of_scope':'该入口只有既有资产转移、额度减少或其他范围外效果，可暂缓。'}
FIELDS={'verdict':{'type':'string','enum':['confirmed','refuted','unresolved']},
        'credit':{'type':'string'},'basis':{'type':'string'},'reason':{'type':'string'},
        'citations':{'type':'array','items':{'type':'string'}}}
SCHEMA={'type':'object','properties':FIELDS,'additionalProperties':False,'required':list(FIELDS)}
MODELS=['decider','taint']


def body(mode,packet):
    prompt=(HERE/'prompt.txt').read_text()
    if mode=='decider':
        return encoded({'model':api.MODEL,'state':packet,'questions':{'route':{'type':'choice',
                        'instructions':prompt+' 仅输出预筛选择，任何难以判断的情况均保留。',
                        'criteria':CHOICES}}})
    return encoded({'model':MODEL,'tools':[],'store':False,'reasoning':{'effort':'high'},
                    'max_output_tokens':16000,'instructions':prompt,'input':json.dumps(packet,ensure_ascii=False),
                    'text':{'format':{'type':'json_schema','name':'credit_review','strict':True,'schema':SCHEMA}}})


def load_packets():
    return json.loads(gzip.decompress((HERE/'inputs.json.gz').read_bytes()))


def lock():
    packets=load_packets()
    hashes={k:{m:sha(body(m,p)) for m in MODELS} for k,p in packets.items()}
    files=['detector.cjs','frontend.cjs','prepare.py','controls.sol','prompt.txt','review.py','cohort.json',
           'dev-sources.json','inputs.json.gz','evaluation.json']
    cfg=dict(experiment=215,registry_version=247,registry='experiments/208-public-substep-scan/registry-247.json.gz',
             registry_sha256='aeb5eb2b254f69ffa657e7107c8d1bc12f7ecca00e0b2852a9334e919a17dcb0',
             question='公开入口是否在缺少同主体、同对象有效依据的情况下增加可计量权益？',
             family_record='misc/planning/detector-families.md',selection='六个已知开发项目的生产合约和四个指定合法入口。全库静态计数按项目、源码、实例和签名去重。',
             evaluation='以指定外层入口和根因匹配。两个模型独立处理相同候选。仅终审 confirmed 发出报警，待核与失败单列。见 evaluation.json。',
             budget=dict(entries=len(packets),unique_requests_per_model=len(packets),semantic_retries=0,
                         transport_attempts_max=3,full_corpus_model_calls=0),
             models={'decider':[api.MODEL,VERSION],'taint':[MODEL,'high',16000]},requests=hashes,
             files={p:sha((HERE/p).read_bytes()) for p in files})
    freeze('manifest.json',encoded(cfg))


def verified():
    cfg=json.loads((HERE/'manifest.json').read_bytes())
    for file,digest in cfg['files'].items():
        assert sha((HERE/file).read_bytes())==digest,file
    packets=load_packets()
    assert set(cfg['requests'])==set(packets)
    return cfg,packets


def route(raw, journal, client, key):
    path=journal/(sha(raw)+'-decider.json')
    row=json.loads(path.read_bytes()) if path.exists() else {'request_sha256':sha(raw),'attempts':[]}
    assert row['request_sha256']==sha(raw)
    for i in range(len(row['attempts']),3):
        if row['attempts'] and row['attempts'][-1]['state'] not in ('connect_failure','rate_limited'):
            break
        attempt={'state':'dispatching'}
        row['attempts'].append(attempt)
        save(path,row)
        try:
            response=client.post(api.ENDPOINT,content=raw,headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
        except httpx.RequestError as e:
            attempt.update(state='connect_failure' if isinstance(e,(httpx.ConnectError,httpx.ConnectTimeout)) else 'unknown',
                           error=type(e).__name__)
        else:
            attempt.update(status=response.status_code,raw_response=response.text)
            attempt['state']='received' if response.status_code==200 else 'rate_limited' if response.status_code==429 else 'http_failure'
        save(path,row)
        if attempt['state']=='rate_limited' and i<2:
            try:
                delay=float(response.headers.get('retry-after',30))
            except ValueError:
                delay=30
            if delay>60:
                break
            time.sleep(max(2,delay))
    return row['attempts'][-1]


def outcome(mode,attempt,packet):
    if attempt['state']!='received':
        return {'status':attempt['state']}
    try:
        data=json.loads(attempt['raw_response'])
        if mode=='decider':
            return dict(status='valid',choice=api.validated_answer(data,VERSION)['choice'])
        if data['status']!='completed':
            return dict(status=data['status'])
        assert data['model']==MODEL and data['reasoning']['effort']=='high'
        messages=[c['text'] for m in data['output'] if m['type']=='message' for c in m['content'] if c['type']=='output_text']
        assert len(messages)==1
        ans=json.loads(messages[0])
        assert set(ans)==set(FIELDS) and ans['verdict'] in FIELDS['verdict']['enum']
        assert all(isinstance(ans[k],str) for k in ('reason','credit','basis'))
        assert isinstance(ans['citations'],list) and set(ans['citations'])<=set(packet['documents'])
        assert ans['verdict']=='unresolved' or ans['citations']
        return dict(status='valid',**ans)
    except (TypeError,KeyError,ValueError,AssertionError):
        return dict(status='invalid_response')


def run(mode):
    cfg,packets=verified()
    journal=HERE/'receipts'
    journal.mkdir(exist_ok=True)
    name=api.KEY_NAME if mode=='decider' else 'OPENAI_API_KEY'
    key=os.environ.get(name) or dotenv_values(ROOT/'.env',interpolate=False).get(name)
    if not key:
        raise SystemExit('Missing credential for '+mode)
    def one(item):
        k,p=item
        raw=body(mode,p)
        assert sha(raw)==cfg['requests'][k][mode]
        with httpx.Client(timeout=httpx.Timeout(360,connect=20)) as client:
            a=submit(raw,journal,client,lambda:key) if mode=='taint' else route(raw,journal,client,key)
        return outcome(mode,a,p)['status']
    with (HERE/(mode+'.lock')).open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with ThreadPoolExecutor(max_workers=5 if mode=='taint' else 2) as pool:
            for i,status in enumerate(pool.map(one,sorted(packets.items())),1):
                print(mode,i,len(packets),status,flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=['lock',*MODELS])
    mode=cli.parse_args().mode
    lock() if mode=='lock' else run(mode)
