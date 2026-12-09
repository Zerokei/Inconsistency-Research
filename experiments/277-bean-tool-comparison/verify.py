"""Recompute the case table from frozen stages and verify every cited output offline."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
CLAIM='claim(address[],uint256[],uint256[],uint256,uint256,bytes)'


def read(p):
    return json.loads(gzip.decompress(p.read_bytes()) if p.suffix=='.gz' else p.read_bytes())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def compute():
    m=read(HERE/'manifest.json')
    registry=gzip.decompress((HERE/m['registry_snapshot']).read_bytes())
    assert sha(registry)==m['registry_sha256']
    r=json.loads(registry)
    assert r['registry_version']==m['registry_version'] and m['detector_target'] is None
    case,=[c for c in r['cases'] if c['case_id']==m['case']]
    assert case['evaluation_reference']['sha256']==m['source_ref'] and case['status']=='classified'
    src,=m['sources'].values()
    raw=(ROOT/src['path']).read_bytes()
    assert sha(raw)==src['sha256']==case['source_files'][0]['sha256']
    for name,expected in m['implementation_sha256'].items():
        assert sha((ROOT/name).read_bytes())==expected,name
    pin=read(HERE/'scanner/e1-request-pin.json')['sha256']
    wire=(HERE/'scanner/e1-request.json').read_bytes()
    assert sha(wire)==pin
    receipt=read(HERE/'scanner/receipts'/(pin+'-taint.json'))
    assert receipt['request_sha256']==pin
    attempt=receipt['attempts'][-1]
    resp=json.loads(attempt['raw_response'])
    assert resp['status']=='completed' and attempt['http_status']==200 and attempt['state']=='received'
    reply,=[json.loads(c['text']) for o in resp['output'] if o['type']=='message' for c in o['content'] if c['type']=='output_text']
    task=json.loads(json.loads(wire)['input'])
    assert task==read(HERE/'scanner/e1-packet.json') and task['observations']['entry'][2]==CLAIM
    assert all(str(n) in {line.partition(' ')[0] for d in task['documents'] for line in d['lines']} for n in reply['source_lines'])
    assert reply['verdict']=='confirmed' and '同一签名' in reply['legal_explanation'] and 1905 in reply['source_lines']
    e3=read(HERE/'scanner/e3-static.json')
    assert e3['source']==src['sha256'] and e3['state']=='typed' and CLAIM not in {c['signature'] for c in e3['candidates']}
    pre=read(HERE/'actaint/preflight/output/host-result.json')
    ac=read(HERE/'actaint/detect/output/result.json')
    assert pre['status']=='preflight_ready' and pre['candidate_contracts']==1 and ac['status']=='completed'
    assert sha((HERE/'actaint/detect/input'/src['name']).read_bytes())==src['sha256']
    report,=[c['taint_report'] for c in ac['contracts'] if c['contract']=='Bean']
    assert all(s in report for s in ('Function:claim','signatureClaimed','tokenClaimed','repeatedly'))
    arms=[
        dict(tool='Scanner',root_hit=True,entry_alarm=True,status='同根因命中',reason='E1 终审指出首次领取后原签名仍可触发再次扣款。记一次家族外命中。E3 V2 的静态候选未包含 claim。',detector='E1',family_result='Other_TP'),
        dict(tool='ACTaint',root_hit=True,entry_alarm=True,status='同根因命中',reason='Sink 阶段选中 claim 的库存转账，Taint 最终报告明确指出两个已领取标记只写不查，同一有效签名可重复获得付款。',model_tasks=ac['model_requests_attempted'])]
    requests={}
    for arm,title in [('gpt-4o','TRACE · GPT-4o'),('gpt-6-luna','TRACE · Luna 原版'),('luna-json','TRACE · Luna 裸 JSON 兼容')]:
        folder=HERE/arm
        ident,=map(read,(folder/'files').glob('*.json.gz'))
        native='gpt-6-luna' if arm=='luna-json' else arm
        key=ident['request']
        record=read(HERE/native/'receipts'/key[:2]/(key+'.json.gz'))
        assert record['stage']=='SensFuncIdentify' and record['http']==200 and record['response']['status']=='completed'
        assert raw.decode() in record['request']['input'][0]['content']
        assert sha(json.dumps([record['stage'],record['attempt'],record['request']],ensure_ascii=False,sort_keys=True).encode())==key
        requests[arm]=key
        static={f.name:read(f) for f in (folder/'static').glob('*.gz')}
        generated={f.name:read(f) for f in (folder/'generated').glob('*.gz')}
        assert static.keys()==generated.keys() and len(static)==len(ident['candidates'])
        for name,g in generated.items():
            assert g['status']=='compiled' and static[name]['status']=='decision' and not static[name]['subprocess_failures']
            job=g['key']
            assert static[name]['key']==job
            for ref in g['completion']+g['repairs']:
                rec=read(folder/'receipts'/ref[:2]/(ref+'.json.gz'))
                assert sha(json.dumps([rec['stage'],rec['attempt'],rec['request']],ensure_ascii=False,sort_keys=True).encode())==ref
                assert rec['http']==200 and rec['response']['status']=='completed'
        if arm=='gpt-6-luna':
            assert ident['status']=='identification_failed' and ident['error']=='no JSON fence' and not static
            entry=False
            reason='原作者提取器未接受识别答复的裸 JSON，未进入静态判定。'
        else:
            name,=[k for k,g in generated.items() if g['name']=='claim']
            claim=static[name]
            member,=[c for c in ident['candidates'] if c['name']=='claim']
            assert member['start']==1863 and member['end']==1908
            if arm=='gpt-4o':
                assert all(d['result']=='Secure' for d in static.values())
                assert claim['return_line']==168 and set(claim['modifiers'])=={'whenNotPaused','nonReentrant'}
                entry=False
                reason='claim 入选并编译。分类器看到 whenNotPaused 和 nonReentrant 后返回 Secure，10 个候选均无报警。'
            else:
                assert requests[native]==key
                assert claim['return_line']==292 and claim['result']=='State variable modification without permission control.'
                assert '_transfer(' not in generated[name]['code'] and 'function claim(bytes32 _signature)' in generated[name]['code']
                assert all(s['result']=='Secure' for k,s in static.items() if k!=name)
                entry=True
                reason='claim 产生一次状态写入报警。最终分析的补全函数只剩设置标记，缺少原入口的验证及付款，报警未指出已兑现权益再次获付。'
        arms.append(dict(tool=title,root_hit=False,entry_alarm=entry,status=('仅定位入口' if entry else '未命中' if arm=='gpt-4o' else '未命中（解析失败）'),reason=reason,static_decisions=len(static)))
    archived=[]
    for model in ('gpt-codex-5.3','claude-opus-4.7','glm-5.1'):
        path=ROOT/f'experiments/01-baseline/results/eval/{model}_strict.json'
        row,=[e for e in read(path)['entries'] if e['audit_id'].endswith(m['case'].split('-')[2])]
        assert row['recall_score']==row['recall_total']==1
        raw_path=ROOT/'experiments/01-baseline/results/raw'/row['audit_id']/(model+'.txt')
        assert 'signatureclaimed' in raw_path.read_text().lower() and 'replay' in raw_path.read_text().lower()
        archived.append(dict(model=model,root_hit=True,strict_score='1/1',raw_sha256=sha(raw_path.read_bytes()),judge_path=str(path.relative_to(ROOT))))
    return dict(registry_version=m['registry_version'],case=m['case'],project='AzukiDAO / Bean',finding=m['finding'],detector_target=None,arms=arms,historical_models=archived)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    out=parser.parse_args()
    expected=compute()
    if out.write:
        (HERE/'results.json').write_text(json.dumps(expected,ensure_ascii=False,indent=2)+'\n')
    else:
        assert read(HERE/'results.json')==expected
        for line in (HERE/'SHA256SUMS').read_text().splitlines():
            h,name=line.split('  ',1)
            assert sha((HERE/name).read_bytes())==h,name
    print('Bean V-1：五组工具配置和三份历史严格根因裁决已复核。')
