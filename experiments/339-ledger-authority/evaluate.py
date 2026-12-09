"""Recompute alert counts and compare same-root witnesses on the archived graph runs."""
import argparse
import importlib.util
from collections import Counter, defaultdict
from run import HERE, read, write, canonical, digest, baseline, profile_table
from witnesses import witnesses, load
spec=importlib.util.spec_from_file_location('frozen338', HERE.parent/'338-full-decider-replay/evaluate.py')
frozen=importlib.util.module_from_spec(spec)
spec.loader.exec_module(frozen)


def report_indices(run):
    # The report folds an empty-array witness only when the same decision is
    # already risky at that entry. Keep the actual report order per detector.
    by = defaultdict(list)
    for i,r in enumerate(run['entries']):
        prior=set()
        for j,d in enumerate(r['decisions']):
            if not any(d['risk']):
                continue
            key=tuple(canonical(d[k]) for k in ('family','kind','site','operands'))
            if not ('empty_arrays' in d.get('semantic_evidence',{}) and key in prior):
                by[d['family']].append([i,j])
            prior.add(key)
    return [p for family in sorted(by) for p in by[family]]


def metrics(runs,items):
    family,kind,signature=Counter(),Counter(),Counter()
    entries,sites=set(),set()
    self_to_caller=0
    for name,run in runs.items():
        job=name.rsplit('--',1)[0]
        src={s['path']:s['sha256'] for s in run['sources']}
        for i,j in items[name]:
            r=run['entries'][i]
            d=r['decisions'][j]
            e=r['entry']
            family[d['family']]+=1
            kind[d['kind']]+=1
            if d['kind']=='destination' and d['operands']['scope'][-1]=='S' and d['operands']['object']=='U':
                self_to_caller+=1
            signature[e['signature'].split('(')[0]]+=1
            entries.add((job,*baseline.entry_key(e)))
            sites.add((job,src[d['site'][0]],*d['site'][3:]))
    return dict(rows=family.total(),family=dict(family),kinds=dict(kind),
                entries=len(entries),sites=len(sites),self_to_caller=self_to_caller,entry_names=dict(signature.most_common(18)))


def align(before,after,old_items,new_items):
    removed,created,same_effect,proofs=Counter(),Counter(),Counter(),Counter()
    candidates = {}
    for name,a in before.items():
        b=after[name]
        matched=defaultdict(list)
        for i,j in old_items[name]:
            d=a['entries'][i]['decisions'][j]
            matched[i,d['effect'],tuple(d['site']),d['family']].append(d)
        fresh=defaultdict(list)
        for i,j in new_items[name]:
            d=b['entries'][i]['decisions'][j]
            fresh[i,d['effect'],tuple(d['site']),d['family']].append((j,d))
        rows=[]
        for entry,eff,site,fam in sorted(matched.keys()|fresh.keys()):
            key=(entry,eff,site,fam)
            left=matched[key].copy()
            right=fresh[key].copy()
            for j,d in right[:]:
                hit=next((x for x in left if (x['kind'],x['operands'])==(d['kind'],d['operands'])),None)
                if hit is not None:
                    if d != hit:
                        rows.append((entry,j,d))
                    left.remove(hit)
                    right.remove((j,d))
            paired=min(len(left),len(right))
            for d,(_,v) in zip(left[:paired],right[:paired],strict=True):
                same_effect[d['kind']+' -> '+v['kind']]+=1
            for d in left[paired:]:
                removed[d['kind']]+=1
                decisions=[v for v in b['entries'][entry]['decisions'] if v['effect']==eff and tuple(v['site'])==site]
                if any(v['kind']=='allowance update' for v in decisions):
                    proofs['scoped allowance update']+=1
                elif d['kind']=='ledger credit' and any(v['kind']=='debit' for v in decisions):
                    proofs['debit direction']+=1
                elif any('paired allowance consumption' in v['basis_sources'] for v in decisions):
                    proofs['paired allowance consumption']+=1
                elif any('paired balance debit' in v['basis_sources'] for v in decisions):
                    proofs['paired balance debit']+=1
                else:
                    proofs['other']+=1
            for j,d in right[paired:]:
                created[d['kind']]+=1
            for j,d in right:
                rows.append((entry,j,d))
        per_entry=defaultdict(list)
        for i,j,d in rows:
            per_entry[i].append((j,d))
        job,number=name.rsplit('--',1)
        candidates[job,int(number)]=dict(entries=[dict(entry=b['entries'][i]['entry'],
            indices=[j for j,_ in group],decisions=[d for _,d in group]) for i,group in per_entry.items()])
    return dict(removed=dict(removed),created=dict(created),reclassified=dict(same_effect),removal_evidence=dict(proofs)),candidates


def evaluate():
    before=load(338,'runs.json.gz')
    after=read(HERE/'runs.json.gz')
    lock=read(HERE/'manifest.json')
    repo=HERE.parent.parent
    for name in ('cohort','source_profiles'):
        assert digest((repo/lock[name]).read_bytes())==lock[name+'_sha256']
    assert digest((repo/'Scanner/scanner/authorization/rule.py').read_bytes())==lock['graph_rule_sha256']
    old_items=read(HERE/'baseline-items.json.gz')
    new_items=read(HERE/'items.json.gz')
    assert before.keys()==after.keys()==new_items.keys()==old_items.keys()
    table=profile_table()
    queries=set()
    stage_delta=[]
    for name,a in before.items():
        b=after[name]
        job,n=name.rsplit('--',1)
        baseline.validate_profile(b,table[job,int(n)],lock)
        assert a['implementation']==lock['baseline_implementation']
        assert all(a[k]==b[k] for k in ('sources','compiler','config','diagnostics','compiled','run_config'))
        for k in b['stages']:
            delta=set(b['stages'][k]['issues'])-set(a['stages'][k]['issues'])
            if delta:stage_delta.append([name,k,sorted(delta)])
        assert [r['entry'] for r in a['entries']]==[r['entry'] for r in b['entries']]
        for e,f in zip(a['entries'],b['entries'],strict=True):
            assert e['limitations']==f['limitations'],(name,e['entry'],f.get('limitations'))
        old_q={s['request_sha256']:s for s in a['semantic_requests']}
        for s in b['semantic_requests']:
            assert s==old_q[s['request_sha256']] and s['status']=='cache'
            queries.add(s['request_sha256'])
        for run,items in ((a,old_items),(b,new_items)):
            assert sorted(report_indices(run))==sorted(items[name])
    witness={}
    for root,rows in witnesses(before).items():
        preserved=[]
        for name,i,j in rows:
            d=before[name]['entries'][i]['decisions'][j]
            matched=next((p for p,x in enumerate(after[name]['entries'][i]['decisions']) if x==d),None)
            if matched is None:
                continue
            def emitted(run, items):
                return next((q for k,q in items if k==i and all(
                    run['entries'][k]['decisions'][q][field]==d[field]
                    for field in ('family','kind','site','operands'))),None)
            previous_row=emitted(before[name],old_items[name])
            report_row=emitted(after[name],new_items[name])
            if previous_row is not None and report_row is not None:
                assert baseline.solve_graph(canonical(d['graph']))==dict(feasible=True,risk=[True])
                preserved.append(dict(profile=name,entry=i,old=j,current=matched,report_decision=report_row,decision_sha256=digest(canonical(d))))
        witness[root]=preserved
    diff,delta=align(before,after,old_items,new_items)
    risks,related=frozen.evidence(delta)
    unmatched={k for k,v in load(338,'results.json')['roots'].items() if not v['matched']}
    panel = defaultdict(Counter)
    for r in read(HERE/'prior-fp-panel.json'):
        k,i,j=r['profile'],r['entry'],r['decision']
        d=before[k]['entries'][i]['decisions'][j]
        assert [i,j] in old_items[k]
        at_site = [after[k]['entries'][i]['decisions'][q] for entry,q in new_items[k] if entry==i and
                   after[k]['entries'][i]['decisions'][q]['site']==d['site']]
        panel[r['label']]['total']+=1
        panel[r['label']]['no_alert_at_site']+=int(not at_site)
    return dict(prior_fp_panel=panel,before=metrics(before,old_items),after=metrics(after,new_items),changes=diff,old_roots=witness,
                related_unmatched={k:v for k,v in related.items() if k in unmatched},
                new_or_changed=risks,semantic_requests=len(queries),new_stage_issues=stage_delta)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--freeze',action='store_true')
    args=ap.parse_args()
    result=evaluate()
    if args.freeze:
        write(HERE/'results.json',result)
        paths=['manifest.json','baseline-items.json.gz','prior-fp-panel.json','items.json.gz','runs.json.gz',
               'results.json','../338-full-decider-replay/runs.json.gz','../338-full-decider-replay/results.json']
        write(HERE/'artifacts.json',{p:digest((HERE/p).read_bytes()) for p in paths})
    else:
        assert read(HERE/'results.json')==result
        for path,expected in read(HERE/'artifacts.json').items():
            assert digest((HERE/path).read_bytes())==expected,path
    print('reports',result['before']['rows'],result['after']['rows'],'retained',
          sum(bool(x) for x in result['old_roots'].values()),'related',list(result['related_unmatched']))
