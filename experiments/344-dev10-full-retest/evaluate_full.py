"""Reconcile emitted alerts and solve same-root GT witnesses from the frozen dev10 runs."""
import argparse
from collections import Counter, defaultdict
import gzip
from pathlib import Path
from statistics import median
from run_cohort import HERE, EX, ROOT, LOCK, PANEL, baseline, canonical, digest, read, write, atomic, profile_table
from scanner.authorization.decider import CreditDecider


def verified(folder, name):
    assert digest((folder/name).read_bytes())==read(folder/'artifacts.json')[name]
    return read(folder/name)


def key(d):
    return (d['family'],d['kind'],d['effect'],tuple(d['site']),canonical(d['operands']))


def old_alerts():
    base=EX/LOCK['previous_full']
    runs=verified(base,'runs.json.gz')
    items=verified(base,'items.json.gz')
    return runs,items


def inventory(run):
    rows=run['entries']
    emitted={tuple(v) for v in run['items']}
    assert len(emitted)==len(run['items'])
    sites=set()
    families,kinds=Counter(),Counter()
    for i,j in emitted:
        d=rows[i]['decisions'][j]
        assert d['feasible'] and d['risk']==[True] and d['family'] in LOCK['detectors']
        loc=d['site']
        sites.add((loc[0],loc[3],loc[4]))
        families[d['family']]+=1
        kinds[d['kind']]+=1
    return dict(alerts=len(emitted),sites=len(sites),families=dict(families),kinds=dict(kinds))


def verify_witness(run,i,j,reported):
    d=run['entries'][i]['decisions'][j]
    assert [i,reported] in run['items']
    emitted=run['entries'][i]['decisions'][reported]
    assert (key(d)[:2],d['site'],d['operands'])==(key(emitted)[:2],emitted['site'],emitted['operands'])
    for z in (d,emitted):
        assert z['feasible'] and z['risk']==[True]
        assert baseline.solve_graph(canonical(z['graph']))==dict(feasible=True,risk=[True])
    return dict(entry=i,decision=j,report_decision=reported,decision_sha256=digest(canonical(d)))


def witness_index(row,d):
    matches=[i for i,z in enumerate(row['decisions']) if z==d]
    if not matches:
        matches=[i for i,z in enumerate(row['decisions']) if key(z)==key(d)]
    assert len(matches)<=1
    return matches[0] if matches else None


def known_roots(runs,old):
    frozen=verified(EX/LOCK['previous_full'],'results.json')['witnesses']
    roots=defaultdict(list)
    for root,refs in frozen.items():
        for ref in refs:
            name,i,j=ref['profile'],ref['entry'],ref['current']
            row=runs[name]['entries'][i]
            before=old[name]['entries'][i]
            assert row['entry']==before['entry']
            d=before['decisions'][j]
            assert digest(canonical(d))==ref['decision_sha256']
            j1=witness_index(row,d)
            r1=witness_index(row,before['decisions'][ref['report_decision']])
            if j1 is not None and r1 is not None and [i,r1] in runs[name]['items'] and row['decisions'][j1]['risk']==[True]:
                roots[root].append(dict(profile=name,**verify_witness(runs[name],i,j1,r1)))
    panel=verified(PANEL,'runs.json.gz')
    results=verified(PANEL,'results.json')
    score=read(PANEL/'score-v2.json')
    assert score['results_sha256']==digest((PANEL/'results.json').read_bytes())
    for root,item in score['new_roots'].items():
        name=LOCK['instance_profile'] if item['run']=='normal-configuration' else item['run']
        assert root not in roots
        for i,j,risk in results['targets'][item['run']]:
            prev=panel[item['run']]['entries'][i]
            row=runs[name]['entries'][i]
            assert risk and row['entry']==prev['entry']
            current=witness_index(row,prev['decisions'][j])
            assert current is not None and row['decisions'][current]==prev['decisions'][j]
            roots[root].append(dict(profile=name,**verify_witness(runs[name],i,current,current)))
    return roots


def changed_alerts(runs,previous,indices):
    reference=dict(previous)
    items=dict(indices)
    for n,prefix in [(341,''),(342,'after-')]:
        folder=next(EX.glob(str(n)+'-*'))
        reference.update(verified(folder,prefix+'runs.json.gz'))
        items.update(verified(folder,prefix+'items.json.gz'))
    # 343 already adjudicated both targets and corrected the scoring of #7.
    panel=verified(PANEL,'runs.json.gz')
    for name in read(PANEL/'manifest.json')['panel']+read(PANEL/'manifest.json')['controls']:
        selected='normal-configuration' if name==LOCK['instance_profile'] else name
        reference[name]=panel[selected]
        items[name]=panel[selected]['items']
    changes=[]
    for name,run in sorted(runs.items()):
        seen=Counter()
        old=reference[name]
        assert [r['entry'] for r in old['entries']]==[r['entry'] for r in run['entries']]
        for i,j in items[name]:
            seen[i,digest(canonical(old['entries'][i]['decisions'][j]))]+=1
        for i,j in run['items']:
            row=run['entries'][i]
            d=row['decisions'][j]
            identity=(i,digest(canonical(d)))
            if seen[identity]:
                seen[identity]-=1
            else:
                changes.append(dict(profile=name,entry=i,decision=j,host=row['entry']['host'],
                                    signature=row['entry']['signature'],kind=d['kind'],site=d['site'],
                                    object=d['operands']['object'],decision_sha256=identity[1]))
    return changes


def summarize(runs, inspections):
    table={f'{job}--{i}':p for (job,i),p in profile_table().items()}
    assert set(runs)==set(table) and len(runs)==LOCK['profiles']
    cases=read(baseline.EVAL/'roots.json')
    cohort=read(ROOT/LOCK['cohort'])
    assert cases.keys()==cohort['included'].keys() and len(cases)==LOCK['roots']
    projects=defaultdict(set)
    for root,case in cases.items():
        assert sorted(case['findings'])==sorted(cohort['included'][root]['findings'])
        for job in case['scenarios']:
            projects[job].add(case['project'])
    previous,indices=old_alerts()
    hist=verified(EX/LOCK['previous_full'],'results.json')
    roots=known_roots(runs,previous)
    matches=changed_alerts(runs,previous,indices)
    extra=read(HERE/'adjudication.json') if (HERE/'adjudication.json').is_file() else {}
    if not inspections:
        assert {d['decision_sha256'] for d in matches}==set(extra)
        for change in matches:
            assessment=extra[change['decision_sha256']]
            scenario=change['profile'].rsplit('--',1)[0]
            assert set(assessment['compared_roots'])=={k for k,c in cases.items() if scenario in c['scenarios']}
            hit=assessment['roots']
            for root in hit:
                n,i,j=change['profile'],change['entry'],change['decision']
                assert n.rsplit('--',1)[0] in cases[root]['scenarios']
                roots[root].append(dict(profile=n,**verify_witness(runs[n],i,j,j)))
    ranking=[]
    requests={}
    statuses=defaultdict(Counter)
    entries=0
    for name,run in sorted(runs.items()):
        baseline.validate_profile(run,table[name],LOCK)
        assert run['compiled']==previous[name]['compiled'] and run['diagnostics']==previous[name]['diagnostics']
        assert bool(run['instance_state'])==(name==LOCK['instance_profile'])
        assert run['run_config']['detectors']==LOCK['detectors']
        for q in run['semantic_requests']:
            assert q['choice'] in ('yes','no') and q['status']=='cache'
            assert requests.setdefault(q['request_sha256'],q['choice'])==q['choice']
        for stage,v in run['stages'].items():
            statuses[stage][v['status']]+=1
        job,idx=name.rsplit('--',1)
        owners,code=baseline.original(job,int(idx))
        for refs in roots.values():
            for ptr in refs:
                if ptr['profile']==name:
                    row=run['entries'][ptr['entry']]['entry']
                    assert (row['host_file'],row['host']) in code and baseline.entry_key(row) in owners
        inv=inventory(run)
        entries+=len(run['entries'])
        ranking.append(dict(profile=name,project=' / '.join(sorted(projects[job])),previous=len(indices[name]),**inv))
    ranking.sort(key=lambda v:(-v['alerts'],v['profile']))
    families=Counter()
    for row in ranking:
        families.update(row['families'])
    bodies=verified_requests(requests)
    replayed=sorted(name for name,run in runs.items()
                    if any(q['request_sha256'] in bodies for q in run['semantic_requests']))
    report=dict(profiles=len(runs),scenarios=len({n.rsplit('--',1)[0] for n in runs}),entry_records=entries,
                diagnostics_profiles=sorted(n for n,r in runs.items() if r['diagnostics']),empty_entries=sorted(n for n,r in runs.items() if not r['entries']),
                incomplete_profiles=sorted(n for n,r in runs.items() if any(v['status']=='incomplete' for v in r['stages'].values())),
                supplemented_requests=len(bodies),supplemented_profiles=replayed,
                analysis_stages=statuses,report_rows=sum(families.values()),families=families,
                previous_rows=sum(hist['after'].values()),previous_gt=len(hist['witnesses']),total_gt=len(cases),
                matched=sum(bool(v) for v in roots.values()),previous_gt_retained=sum(bool(roots.get(k)) for k in hist['witnesses']),
                matched_in_57=sum(bool(roots.get(k)) for k,v in cases.items() if v['fit']=='direct'),
                previous_gt_lost=[k for k in hist['witnesses'] if not roots.get(k)],
                new_gt=[k for k in cases if roots.get(k) and k not in hist['witnesses']],
                unique_requests=len(requests),request_answers=Counter(requests.values()),median_alerts=median(r['alerts'] for r in ranking),
                ranking=ranking,changed_alerts=matches,
                roots={k:dict(matched=bool(roots.get(k)),witnesses=roots.get(k,[])) for k in cases})
    assert report['scenarios']==LOCK['scenarios'] and len(report['roots'])==LOCK['roots']
    return report


def verified_requests(choices):
    manifest=read(HERE/'request-manifest.json')
    bodies=read(HERE/'requests.json')
    assert digest((HERE/'requests.json').read_bytes())==manifest['sha256']
    assert len(bodies)==manifest['unique']
    assert {p.stem for p in (HERE/'receipts').glob('*/*.json')}==set(bodies)
    decider=CreditDecider(HERE/'receipts',False,False)
    for sha,body in bodies.items():
        answer=decider.binary(body['state'],body['questions'])
        assert answer==dict(status='cache',choice=choices[sha],request_sha256=sha)
    return bodies


def alert_index(runs,result):
    linked=defaultdict(set)
    for root,item in result['roots'].items():
        for ref in item['witnesses']:
            linked[ref['profile'],ref['entry'],ref['report_decision']].add(root)
    rows=[]
    for profile,run in sorted(runs.items()):
        for i,j in sorted(run['items']):
            entry=run['entries'][i]
            d=entry['decisions'][j]
            rows.append(canonical(dict(alert_id=f'{profile}/{i}/{j}', profile=profile,
                                       entry=entry['entry'], family=d['family'], kind=d['kind'],
                                       site=d['site'], operands=d['operands'], decision_sha256=digest(canonical(d)),
                                       verified_gt=sorted(linked[profile,i,j]))))
    assert len(rows)==result['report_rows']
    return b'\n'.join(rows)+b'\n'


def render_ranking(report):
    rows=report['ranking'];total=report['report_rows']
    lines=['# dev10 全量报警排名','',
           f"registry_version 412 修订 2。{report['scenarios']} 个场景，{len(rows)} 份配置，五族共 {total} 条报警。每份配置仅计一次，源码位置按本配置内的文件及字节区间去重。列“变化”比较同配置在实验 340 的实际报告行。#7 在 dev10 使用普通部署配对。",'',
           '| 排名 | 项目 | 编译配置 | 报警 | 占比 | 源码位置 | dev7 | 变化 | 最多的两类决定（条） |',
           '|---:|---|---|---:|---:|---:|---:|---:|---|']
    last=None
    for n,row in enumerate(rows,1):
        k=row['alerts']
        if k!=last: rank=n
        last=k
        kinds='、'.join(f'{t}（{v}）' for t,v in sorted(row['kinds'].items(),key=lambda x:(-x[1],x[0]))[:2]) or '—'
        lines.append(f"| {rank} | {row['project']} | `{row['profile']}` | {k} | {k/total:.1%} | {row['sites']} | {row['previous']} | {k-row['previous']:+d} | {kinds} |")
    return '\n'.join(lines)+'\n'


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--inspect',type=Path)
    parser.add_argument('--freeze',type=Path)
    args=parser.parse_args()
    work=args.inspect or args.freeze
    if work:
        packed={p.name[:-8]:read(p) for p in (work/'profiles').glob('*.json.gz')}
        assert all(not r['missing'] for r in packed.values())
        runs={n:r['run'] for n,r in packed.items()}
    else:
        runs=verified(HERE,'runs.json.gz')
    result=summarize(runs,bool(args.inspect))
    if args.inspect:
        write(work/'review-candidates.json',result['changed_alerts'])
    elif args.freeze:
        atomic(HERE/'runs.json.gz',gzip.compress(canonical(runs),mtime=0))
        atomic(HERE/'alerts.jsonl.gz',gzip.compress(alert_index(runs,result),mtime=0))
        write(HERE/'results.json',result)
        (HERE/'RANKING.md').write_text(render_ranking(result))
        origins={n:r['origin'] for n,r in sorted(packed.items())}
        assert set(origins.values())<={'343','344'}
        write(HERE/'execution.json',dict(origin_by_profile=origins))
        names=['manifest.json','request-manifest.json','requests.json','attempts.jsonl','adjudication.json',
               'runs.json.gz','alerts.jsonl.gz','results.json','RANKING.md','execution.json',
               'run_cohort.py','evaluate_full.py','decide.py']
        names.extend(str(p.relative_to(HERE)) for p in sorted((HERE/'receipts').glob('*/*.json')))
        write(HERE/'artifacts.json',{name:digest((HERE/name).read_bytes()) for name in names})
    else:
        assert result==read(HERE/'results.json') and render_ranking(result)==(HERE/'RANKING.md').read_text()
        assert gzip.decompress((HERE/'alerts.jsonl.gz').read_bytes())==alert_index(runs,result)
        origins=read(HERE/'execution.json')['origin_by_profile']
        assert set(origins)==set(runs) and set(origins.values())<={'343','344'}
        for n,h in read(HERE/'artifacts.json').items():
            assert digest((HERE/n).read_bytes())==h,n
    print({k:result[k] for k in ('profiles','scenarios','report_rows','matched','previous_gt_retained','new_gt','unique_requests')},
          'changed alert rows requiring comparison:',len(result['changed_alerts']))
