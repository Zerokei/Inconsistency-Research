"""Rebuild the offline experiment manifest from the completed cohort and scratch cache."""
import argparse
from collections import Counter
from pathlib import Path
import sys
sys.dont_write_bytecode = True

from backtest import HERE, ROOT, DEC_MODEL, DEC_VERSION, canonical, digest, read, request_bytes, study, write
from evaluate370 import evaluate

def freeze(work):
    if (HERE/'offline-manifest.json.gz').exists():
        raise SystemExit('完整离线基线已归档；使用 verify.py 复核。重建离线产物请使用独立实验副本。')
    result, changes, candidates = evaluate()
    write(HERE/'results.json',result)
    write(HERE/'added.json.gz',changes)
    write(HERE/'candidates.json.gz',candidates)
    requests, receipts = {}, {}
    for n in result['profiles']:
        archive = read(HERE/'offline'/(n+'.json.gz'))
        packets = read(work/'offline'/(n+'.json.gz'))
        assert set(packets) == set(archive['missing_types'])
        for k,b in packets.items():
            assert digest(request_bytes('decider',b)) == k and requests.setdefault(k,b) == b
        for q in archive.get('graph',{}).get('semantic_requests',[]):
            k = q['request_sha256']
            if q['choice'] is not None and k not in receipts:
                item, = (work/'cache').glob('*/'+k+'.json')
                receipts[k] = read(item)
    write(HERE/'missing-requests.json.gz',requests)
    write(HERE/'used-receipts.json.gz',receipts)
    prev = read(study(362)/'manifest.json')
    sources = dict(prev['inputs'])
    for n,files in {
        313:['evaluation/roots.json',*('evaluation/'+band+suffix for band in ('low','mid','high')
                                        for suffix in ('-actual.json.gz','-reference.json'))],
        362:['manifest.json','results.json','after-runs.json.gz'],
        367:['results.json'],368:['results.json','alarms.json.gz'],369:['results.json','scanner.tar.gz']
    }.items():
        for file in files:
            path = study(n)/file
            sources[str(path.relative_to(ROOT))] = digest(path.read_bytes())
    outputs = [*sorted((HERE/'offline').glob('*.json.gz')),*(HERE/f for f in
               ('results.json','added.json.gz','candidates.json.gz','adjudication.json','missing-requests.json.gz','used-receipts.json.gz'))]
    write(HERE/'manifest.json',dict(experiment=370,version='1.0.0.dev25',registry_version=412,cohort_revision=2,
          cohort_sha256=prev['cohort_sha256'],source_index=read(study(344)/'manifest.json')['source_profiles'],
          profiles=prev['profiles'],model=DEC_MODEL,response_model=DEC_VERSION,detectors=prev['detectors'],
          implementation_sha256=read(study(369)/'results.json')['implementation_sha256'],
          questions_sha256=read(next((HERE/'offline').glob('formal-c4-backd--1.json.gz')))['report']['run_config']['authorization_graph']['proposal_questions_sha256'],
          inputs=sources,artifacts={str(p.relative_to(HERE)):digest(p.read_bytes()) for p in outputs},
          seed=read(work/'seed.json'),budget=dict(offline_profiles=100,automatic_live_limit=1500,live_sent=0),
          question='冻结输入上 dev25 的同根因覆盖、已裁 FP 去向与回执缺口各是多少？',
          scoring='独立 GT 123；已裁 FP 347 行；五族报警按编译配置、入口和决定；另列七配置及六个传统家族。',
          phase='offline',status='closed_offline_baseline',cases=123,scenarios=91))
    write(HERE/'checkpoint.json',dict(stage='closed_offline_baseline',attempted=100,reports=result['report_profiles'],
          incomplete=result['completion'],missing=len(requests),online_requests=0))

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--work',type=Path,default=Path('/tmp/exp370-cache'))
    freeze(ap.parse_args().work)
