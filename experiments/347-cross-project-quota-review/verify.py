"""Read back same-profile Scanner outputs, original alert identities, and annotated source lines."""
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
import argparse
import json

from inventory import BASE, DEV, HERE, ROOT, canonical, digest, panel, profile_table, read, source, write
from run_cohort import baseline


def summaries(decisions):
    statuses = Counter(r['status'] for r in decisions)
    positive = [r for r in decisions if r['status'] in ('strict','extended')]
    project_summary = {}
    for name in sorted({r['project'] for r in decisions}):
        group = [r for r in decisions if r['project']==name]
        project_summary[name] = dict(Counter(r['status'] for r in group))
    pos_by_tier = {}
    for tier in ('strict','extended'):
        group = [r for r in positive if r['status']==tier]
        pos_by_tier[tier] = dict(families=dict(Counter(r['family'] for r in group)),
            projects=len({r['project'] for r in group}),
            entries=len({(r['project'], r['host'], r['signature']) for r in group}))
    # This second count collapses deployment profiles only when an identical source
    # decision (including effect and graph) belongs to the same project and entry.
    exact = {(r['project'],r['host'],r['signature'],r['entry_source_sha256'],r['sha256']) for r in positive}
    return dict(statuses=statuses, by_project=project_summary, by_tier=pos_by_tier,
                confirmed=len(positive), projects=len({r['project'] for r in positive}),
                distinct_entries=len({(r['project'],r['host'],r['signature']) for r in positive}),
                unique_exact_decisions=len(exact),families=Counter(r['family'] for r in positive))


def evaluate(drafts=None, requested=None):
    lock = read(HERE/'manifest.json')
    for f in ('source_profiles','cohort'):
        assert digest((ROOT/lock[f]).read_bytes())==lock[f+'_sha256']
    assert digest((ROOT/'datasets/manifest.json').read_bytes())==lock['cohort_manifest_sha256']
    for folder,pin in ((BASE,'baseline_artifacts_sha256'),(DEV,'panel_artifacts_sha256')):
        assert digest((folder/'artifacts.json').read_bytes())==lock[pin]
        assert digest((folder/'runs.json.gz').read_bytes())==read(folder/'artifacts.json')['runs.json.gz']
    ranking, excluded, others, selected = panel()
    frozen=read(BASE/'runs.json.gz')
    extra=read(HERE/'additional-runs.json.gz')
    previous=read(DEV/'runs.json.gz')
    assert set(extra)==set(lock['compile'])
    assert set(frozen)-excluded==set(extra)|set(lock['reuse']) and not set(extra)&set(lock['reuse'])
    runs={k:previous[k] for k in lock['reuse']}|extra
    table={f'{job}--{n}':p for (job,n),p in profile_table().items()}
    no_certificate=0
    fields=('entries','items','compiled','sources','config','compiler','diagnostics','instance_state','semantic_requests','run_config')
    for name,r in runs.items():
        baseline.validate_profile(r,table[name],lock)
        assert all(q['choice'] in ('yes','no') and q['status']=='cache' for q in r['semantic_requests'])
        assert all(r[k]==frozen[name][k] for k in fields), name
        no_certificate += not any('quota_evidence' in d for row in r['entries'] for d in row['decisions'])
    assert no_certificate==len(runs)
    assert len(others)==sum(len(r['items']) for r in runs.values())
    metadata={n:{u['path']:u for u in p['sources']} for n,p in table.items()}
    @lru_cache(maxsize=256)
    def lines(profile,path):
        meta=metadata[profile][path]
        return source(meta['sha256'],meta.get('source_path')).decode().splitlines()
    reviewed = defaultdict(list)
    if drafts:
        for b in range(4):
            for row in read(drafts/f'review{b}.json'):
                reviewed[row['id']].append(row)
    else:
        for row in read(HERE/'decisions.json'):
            reviewed[row['id']].append(row)
    assert set(reviewed)=={x['id'] for x in selected}
    final=[]
    for r in selected:
        v,=reviewed[r['id']]
        name,i,j=r['id'].rsplit('/',2)
        d=runs[name]['entries'][int(i)]['decisions'][int(j)]
        assert digest(canonical(d))==r['sha256'] and d['risk']==[True] and d['feasible']
        assert v['status'] in ('strict','extended','other','open') and v['why'] and v['mechanism'] and v['refs']
        if v['status'] in ('strict','extended'):
            assert not r['gt'],r['id']
        refs=[]
        for path,line in v['refs']:
            assert isinstance(line,int) and 1<=line<=len(lines(name,path)), (name,path,line)
            refs.append([path,line])
        source_hash=metadata[name][r['entry_file']]['sha256']
        final.append({k:value for k,value in r.items() if k!='batch'}|dict(status=v['status'],mechanism=v['mechanism'],
                     why=v['why'],refs=refs,entry_source_sha256=source_hash))
        if r['id']==requested:
            print(v['status'],v['why'])
            for p,l in refs:
                print(f'{p}:{l}   {lines(name,p)[l-1].strip()}')
    result=dict(non_maia_profiles=len(runs), recompiled=len(extra), reused=len(lock['reuse']),
                non_maia_alerts=len(others), reviewed=len(selected), selected_profiles=len({r['profile'] for r in final}),
                selected_projects=len({r['project'] for r in final}), selected_families=Counter(r['family'] for r in final),
                profiles_without_certificate=no_certificate,**summaries(final))
    if drafts:
        write(HERE/'decisions.json',final)
        write(HERE/'results.json',result)
        write(HERE/'checkpoint.json',dict(stage='verified',profiles=len(runs),reviewed=len(final)))
        files=('manifest.json','inventory.py','replay.py','verify.py','additional-runs.json.gz','decisions.json','results.json')
        write(HERE/'artifacts.json',{f:digest((HERE/f).read_bytes()) for f in files})
    else:
        assert final==read(HERE/'decisions.json') and result==read(HERE/'results.json')
        for f,sha in read(HERE/'artifacts.json').items():
            assert digest((HERE/f).read_bytes())==sha
    print(json.dumps({k:v for k,v in result.items() if k!='by_project'},ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--freeze',type=Path)
    parser.add_argument('--alert')
    args=parser.parse_args()
    evaluate(args.freeze,args.alert)
