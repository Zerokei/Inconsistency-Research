"""Read-only verification by default. Pass --write once to save the evaluated results."""
import argparse
import gzip
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from review import HERE, transport, work

ROOT = HERE.parents[1]
load = transport.read
def bare(signature):
    return signature.split('(')[0]

def score():
    cfg = load(HERE / 'manifest.json')
    anchors = load(HERE / 'anchors.json')
    ranks_lock = load(HERE / 'lock.json')
    digest = transport.digest
    assert len(anchors) == len(cfg['projects']) == 10
    registry_bytes = gzip.decompress((ROOT / cfg['registry_snapshot']).read_bytes())
    assert hashlib.sha256(registry_bytes).hexdigest() == cfg['registry_sha256']
    registry = {r['case_id']:r for r in json.loads(registry_bytes)['cases']}
    for file, sha in ranks_lock['files'].items():
        assert digest(HERE/file)==sha
    jobs = work()
    cases=[]
    for spec,(gt,title,targets,refs) in zip(cfg['projects'],anchors):
        key=spec['id']
        ref_sources=registry[spec['case_id']]['source_files']
        assert len(ref_sources)==len(spec['source_files'])
        for s,reg in zip(spec['source_files'],ref_sources):
            assert s['sha256']==digest(ROOT/s['path'])==reg['sha256'] and s['path']==reg['path']
            assert s['target_scope']==reg.get('target_scope')
        archive=HERE/'frozen'/f'{key}.json.gz'
        assert digest(archive)==ranks_lock['rank_artifacts'][key]
        report=json.loads(gzip.decompress(archive.read_bytes()))
        packet,body=jobs[key]
        receipt=load(HERE/'receipts'/f'{key}-pairs.json')
        assert receipt['request_sha256']==ranks_lock['requests'][key]==transport.sha(body)
        initial=receipt['status']
        if initial=='incomplete':
            assert receipt['response']['incomplete_details']['reason']=='max_output_tokens'
            receipt=load(HERE/'receipts'/f'{key}-length-recovery.json')
            recovery=json.loads(body)
            recovery['max_output_tokens']=12000
            assert receipt['request_sha256']==transport.sha(transport.encode(recovery))
        assert receipt['status']=='completed' and transport.unpack(receipt['response'])==receipt['answer']
        pair_ids={r['id']:r['functions'] for r in packet['pairs']}
        raw=receipt['answer']['pairs']
        assert len(raw)==len(pair_ids) and {a['id'] for a in raw}==set(pair_ids)
        entries={e['id']:set(e['source']) for e in packet['entries']}
        source_ids={s['id'] for s in packet['source']}
        arms=report['rankings']
        assert len(arms[0])==len(arms[1]) and {r[0] for r in arms[0]}=={r[0] for r in arms[1]}
        assert set(pair_ids)=={r[0] for arm in arms for r in arm[:cfg['K']]}
        registered=[]
        for a in targets:
            r_by_b={}
            for b in refs:
                ranks=[]
                for arm in arms:
                    hits=[i for i,(_,left,right) in enumerate(arm,1) if {bare(left),bare(right)}=={a,b}]
                    assert len(hits)==1,(key,a,b,hits)
                    ranks.append(hits[0])
                r_by_b[b]=ranks
            registered.append({'A':a,'references':r_by_b})
        judgements=[]
        for row in raw:
            functions=pair_ids[row['id']]
            # Some receipts append an explanation after one or more valid source IDs.
            citations=set()
            for text in row['evidence']:
                ids=re.findall(r'\bu\d+:\d+',text)
                assert ids and set(ids)<=source_ids,(key,text)
                citations.update(ids)
            pos=[next((i for i,r in enumerate(arm[:cfg['K']],1) if r[0]==row['id']),None) for arm in arms]
            verdict=row['verdict']
            if verdict=='applicable':
                assert {row['a'],row['b']}==set(functions) and citations
            else:
                assert verdict in ['conditional','unrelated','compatible'] and not row['a'] and not row['b']
            source_extras=citations-set.union(*(entries[e] for e in functions))
            target_pair=any({bare(x) for x in functions}=={a,b} for a in targets for b in refs)
            accepted=(verdict=='applicable' and bare(row['a']) in targets and bare(row['b']) in refs and
                      row['id'] in load(HERE/'adjudications.json')['confirmed_direct'])
            judgements.append(dict(id=row['id'],functions=functions,ranks=pos,verdict=verdict,a=row['a'],b=row['b'],
                                   rule=row['rule'],evidence=sorted(citations),other_context=sorted(source_extras),
                                   registered_pair=target_pair,confirmed_direct=accepted))
        cases.append(dict(gt=gt,sample=key,title=title,frontends=report['modes'],entries=len(report['entries']),
                          pairs=len(arms[0]),registered=registered,initial_receipt=initial,
                          candidates=sorted(judgements,key=lambda r:r['id'])))
    marked=load(HERE/'adjudications.json')
    nominated={r['id'] for c in cases for r in c['candidates'] if r['verdict']=='applicable'}
    assert nominated==set(marked['assessments']),(nominated,set(marked['assessments']))
    total={}
    for idx,arm in enumerate(['chiral_proxy','aligned']):
        rows=[r for c in cases for r in c['candidates'] if r['ranks'][idx]]
        assert len(rows)==len(cases)*cfg['K']
        full=lambda c,k: all(any(rank[idx]<=k for rank in t['references'].values()) for t in c['registered'])
        total[arm]=dict(selected=len(rows),pair_verdicts=dict(Counter(r['verdict'] for r in rows)),
                        complete_retrieval_at_5=sum(full(c,5) for c in cases),
                        diagnostic_at_10=sum(full(c,10) for c in cases),
                        direct_cases=[c['gt'] for c in cases if all(any(r['ranks'][idx] and r['confirmed_direct'] and
                            bare(r['a'])==t['A'] for r in c['candidates']) for t in c['registered'])])
    return dict(summary=total,cases=cases)

def table(data):
    out=['# 两组前五的全部函数对与一次共同源码复核','',
         '名次为各源码包内名次，破折号表示该组未选入。前三列保留完整函数签名以区分重载。模型结论沿用原回复，定向登记复核见报告。','']
    labels={'applicable':'提出迁移','conditional':'需额外前提','compatible':'现有规则相容','unrelated':'无可比授权'}
    for case in data['cases']:
        out.extend([f"## {case['gt']} {case['title']}",'',
            '| 入口一 | 入口二 | 论文重建 | 对齐版 | 源码复核 |','|---|---|---:|---:|---|'])
        for r in sorted(case['candidates'],key=lambda r:(r['ranks'][0] or 100,r['ranks'][1] or 100)):
            a,b=r['functions']
            rule=r['rule'].replace('|','／').replace('\n',' ')
            out.append(f"| `{a}` | `{b}` | {r['ranks'][0] or '—'} | {r['ranks'][1] or '—'} | {labels[r['verdict']]}。{rule} |")
        out.append('')
    return '\n'.join(out)+'\n'

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    args=ap.parse_args()
    data=score()
    result={'score.json':json.dumps(data,ensure_ascii=False,indent=2)+'\n','PAIRS.md':table(data)}
    for filename,content in result.items():
        if args.write:
            with (HERE/filename).open('x') as f: f.write(content)
        else:
            assert (HERE/filename).read_text()==content
    print(json.dumps(data['summary'],ensure_ascii=False))
