"""Summarize frozen TRACE outputs and evidence-based reviews; reject an incomplete join."""
import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from datetime import datetime, timezone

from evaluation import ARM, HERE, PLAN, build, read
from settings import MODEL,microcost


def score(require_all=True):
    panels=build()
    decisions={}
    review_dir=(HERE if MODEL=='gpt-4o' else ARM)/'review'
    for path in sorted(review_dir.glob('*.json')):
        for r in read(path):
            pair=(r['case'],r['key'])
            assert pair not in decisions and r['reason'].strip(),pair
            decisions[pair]=r
    classifications=Counter()
    root_gt=defaultdict(set)
    root_hits=set()
    entry_hits=set()
    name_predictions=set()
    unrelated_names=[]
    cases=[]
    status_sum=Counter()
    used=set()
    for p in panels:
        gt={f['id']:f for f in p['findings']}
        counts=p['states']
        status_sum.update(counts)
        pending=any(counts.get(k) for k in ['candidate_pending','identification_pending'])
        partial=any(counts.get(k) for k in ['identification_failed','unknown','native_no_result','analysis_failure','generation_failure'])
        outcomes=defaultdict(list)
        for w in p['warnings']:
            pair=(p['case'],w['key'])
            for f in gt.values():
                if any(l.get('role') in ('affected_operation','root_cause') and
                       Path(l.get('path') or '').name==Path(w['file']).name and
                       str(l.get('function','')).partition('(')[0].strip()==w['name'] for l in f['locations']):
                    name_predictions.add((p['case'],f['id']))
            r=decisions.get(pair)
            if r is None:continue
            used.add(pair)
            assert r['classification'] in {'gt','entry_only','extra_confirmed','fp','related_context','insufficient'},r
            assert set(r['entry_findings']+r['root_findings'])<=set(gt),r
            assert (r['classification']=='gt')==bool(r['root_findings']),r
            classifications[r['classification']]+=1
            for id_ in r['entry_findings']:entry_hits.add((p['case'],id_))
            for id_ in r['root_findings']:
                root_hits.add((p['case'],id_))
                outcomes[id_].append(w['key'])
        findings=[]
        for id_,f in gt.items():
            root_gt[f['root']].add((p['case'],id_))
            findings.append(dict(id=id_,root=f['root'],entry_hit=(p['case'],id_) in entry_hits,
                                 root_hit=bool(outcomes[id_]),evidence=outcomes[id_],
                                 coverage='partial' if partial or pending else 'complete'))
        cases.append(dict(case=p['case'],coverage='pending' if pending else 'partial' if partial else 'complete',
                          states=counts,warnings=len(p['warnings']),findings=findings))
    alarm_n=sum(x['warnings'] for x in cases)
    if require_all:
        assert not any(r['coverage']=='pending' for r in cases)
        assert len(used)==alarm_n and used==set(decisions),(len(used),alarm_n,set(decisions)-used)
    lookup={r['case']:r for r in cases}
    roots=[]
    for root,members in root_gt.items():
        roots.append(dict(root=root,hit=bool(root_hits&members),entry_hit=bool(entry_hits&members),
                          any_complete_case=any(lookup[c]['coverage']=='complete' for c,_ in members)))
    with sqlite3.connect(ARM/'usage.sqlite') as db:
        usage=[dict(stage=s,status=st,n=n,input_tokens=i,output_tokens=o,cached_tokens=c)
               for s,st,n,i,o,c in db.execute('select stage,status,count(*),sum(input),sum(output),sum(cached) from calls group by stage,status')]
    if MODEL=='gpt-4o':
        usd=sum(microcost(r['input_tokens'],r['output_tokens'],r['cached_tokens']) for r in usage)/1e6
    else:
        usd=0
        for path in (ARM/'receipts').glob('*/*.json.gz'):
            u=read(path)['response'].get('usage') or {}
            d=u.get('input_tokens_details') or {}
            usd+=microcost(u.get('input_tokens',0),u.get('output_tokens',0),d.get('cached_tokens',0),d.get('cache_write_tokens',0) or 0)/1e6
    return dict(registry_version=PLAN['registry_version'],cases=cases,roots=sorted(roots,key=lambda r:(0,int(r['root'])) if r['root'].isdigit() else (1,r['root'])),
                case_status=Counter(x['coverage'] for x in cases),root_hits=sum(r['hit'] for r in roots),
                entry_roots=sum(r['entry_hit'] for r in roots),case_finding_hits=len(root_hits),
                case_entry_finding_hits=len(entry_hits),alarm_classes=classifications,case_warning_count=alarm_n,
                reviewed=len(used),native_states=status_sum,requests=usage,estimated_usd=usd,
                name_matching_case_findings=dict(predicted=len(name_predictions),confirmed=len(name_predictions&root_hits),
                false_proposals=len(name_predictions-root_hits),missed_verified=len(root_hits-name_predictions)))


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--partial',action='store_true')
    cli.add_argument('--out',type=Path)
    args=cli.parse_args()
    result=score(not args.partial)
    if args.out:args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('cases','roots','requests','native_states')},ensure_ascii=False))
