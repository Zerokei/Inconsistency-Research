"""Read-only integrity verification and replay of the frozen offline scoring."""
from collections import Counter
import math
import sys
sys.dont_write_bytecode = True
from backtest import HERE, ROOT, DEC_VERSION, canonical, digest, read, request_bytes, study
from evaluate370 import evaluate

def verify():
    m = read(HERE/'manifest.json')
    assert (m['registry_version'],m['cohort_revision'],m['version']) == (412,2,'1.0.0.dev25')
    for folder,files in ((ROOT,m['inputs']),(HERE,m['artifacts'])):
        for filename,h in files.items():
            assert digest((folder/filename).read_bytes()) == h,filename
    records = read(HERE/'missing-requests.json.gz')
    receipts = read(HERE/'used-receipts.json.gz')
    assert records.keys().isdisjoint(receipts)
    assert all(digest(request_bytes('decider',b)) == k and b['model'] == m['model'] for k,b in records.items())
    for key,p in receipts.items():
        assert p['request']['model']==m['model'] and p['wire_sha256']==key and p['response']['model']==DEC_VERSION
        axis, = p['request']['questions']
        answer = p['response']['answers'][axis]
        prob = answer['probabilities']
        assert set(prob)=={'yes','no'} and answer['type']=='choice' and math.isclose(sum(prob.values()),1,abs_tol=.001)
        assert all(0<=v<=1 for v in prob.values()) and prob[answer['choice']]==max(prob.values())
    expected_keys, used = set(),set()
    for n in m['profiles']:
        store = read(HERE/'offline'/(n+'.json.gz'))
        for k,axis in store['missing_types'].items():
            assert list(records[k]['questions']) == [axis]
            expected_keys.add(k)
        if 'report' in store:
            cfg = store['report']['run_config']
            assert cfg['mode']=='offline' and cfg['detectors']==m['detectors']
            assert cfg['authorization_graph']['proposal_questions_sha256']==m['questions_sha256']
            for row in store['graph']['semantic_requests']:
                if row['choice'] is None:
                    continue
                k = row['request_sha256']
                ans, = receipts[k]['response']['answers'].values()
                assert row['choice']==ans['choice'] and row['status']=='cache'
                used.add(k)
    assert expected_keys==records.keys() and used==receipts.keys()
    r,changes,candidates = evaluate()
    saved=read(HERE/'results.json')
    panel=saved.pop('seven_live',None)
    assert r==saved and changes==read(HERE/'added.json.gz') and candidates==read(HERE/'candidates.json.gz')
    denied = read(HERE/'adjudication.json')['unmatched_root_candidate_groups']
    assert Counter(v['root'] for v in candidates if v['root'] not in r['dev19_gt'])=={k:v['rows'] for k,v in denied.items()}
    assert len(m['profiles'])==100 and len(r['gt'])==123 and sum(r['completion'].values())==100
    assert sum(r['fp_outcomes'].values())==347 and r['missing_total']==len(records)
    assert sum(s['entries'] for s in r['seven'].values()) == 1213
    assert len(r['dev19_gt'])==47 and sum(bool(v) for v in r['gt'].values())==31
    print(f"验证通过。100 份配置，{r['report_profiles']} 份报告，{len(records)} 个唯一缺失请求，31/123 个独立 GT 有离线见证，347 条历史 FP 已对照。")
    if 'seven_live' in m:
        from score_seven import score
        import gzip
        frozen=read(HERE/'offline-manifest.json.gz')
        assert frozen['artifacts']['results.json']==digest(gzip.decompress((HERE/'offline-results.json.gz').read_bytes()))
        assert r==read(HERE/'offline-results.json.gz')
        assert all(m['artifacts'][k]==v for k,v in frozen['artifacts'].items() if k!='results.json')
        assert panel==score(m['seven_live']['rounds'])
        trace=read(HERE/'seven-live/crash-trace.json')
        assert trace['entry']['signature']=='sellTokenForLRC(address,uint256)' and trace['temporary_uses_row_wire']
        assert trace['main_has_references'] and not trace['temporary_has_references']
        assert trace['stack'][-1]['line']==45 and trace['stack'][-1]['function']=='success_at'
        print(f"七配置补齐 {panel['online_receipts']} 份有效回执，1,213 个入口产生 {panel['alerts']} 条报警。")

if __name__=='__main__':
    verify()
