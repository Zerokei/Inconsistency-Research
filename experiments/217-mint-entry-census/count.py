"""Count entry-level overlaps and match the old evaluation identities after screening."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import argparse
import gzip
import json
from pathlib import Path
import subprocess
from replay import BASE, HERE, inventory, sha, encoded


def inspect(unit, baseline):
    if not baseline['candidates']:
        return []
    result=subprocess.run(['node',str(HERE/'mint.cjs')],input=encoded(dict(unit=unit,baseline=baseline)),
                          check=True,stdout=subprocess.PIPE)
    return json.loads(result.stdout)


def count(cache):
    units,_=inventory()
    census=json.loads((BASE/'census.json').read_bytes())
    def process(args):
        u,expected=args
        frozen=json.loads(gzip.decompress((cache/(u['sha']+'.gz')).read_bytes()))
        assert frozen['source']==u['sha'] and frozen['entries']==expected['public_entries']
        assert frozen['state']==expected['state'] and len(frozen['candidates'])==expected['candidates']
        entries=inspect(u,frozen)
        assert {(e['host'],e['signature'],e['line']) for e in entries}=={
            (e['host'],e['signature'],e['line']) for e in frozen['candidates']}
        return entries
    with ThreadPoolExecutor(max_workers=5) as pool:
        groups=list(pool.map(process,zip(units,census,strict=True)))
    # Cross-file joins are restricted to the same registered case, including source aliases.
    def case_set(u):
        return {Path(p).parts[2] for p in u['aliases']}
    targets=[(u,e) for u,group in zip(units,groups) for e in group
             if e['local']==['gated'] and e['signature'].startswith('mint(')]
    oracle=json.loads((BASE/'evaluation.json').read_bytes())
    gt={t['key']:i for i,t in oracle['targets'].items()}
    gt_results={}
    counts=Counter()
    rows=[]
    for u,group in zip(units,groups):
        subtotal=Counter()
        for e in group:
            direct='open' in e['local']
            matched=set()
            for call in e['external']:
                compatible=[(other,t) for other,t in targets if other['project']==u['project'] and
                            case_set(u)&case_set(other) and call['signature']==t['signature'] and
                            (u['sha'],e['host'])!=(other['sha'],t['host'])]
                # A concrete receiver constrains the host. Structural interface matches remain hypotheses.
                concrete=any(call['receiver'] in other['production'] for other in units
                             if other['project']==u['project'] and case_set(u)&case_set(other))
                for other,t in compatible:
                    if not concrete or call['receiver'] in t['bases']:
                        matched.add((other['sha'],t['host'],t['signature']))
            delegated=bool(matched)
            subset='both' if direct and delegated else 'direct_only' if direct else 'delegated_only' if delegated else 'neither'
            subtotal[subset]+=1
            key=sha(encoded([u['sha'],e['host'],e['signature'],e['line']]))
            if key in gt:
                gt_results[gt[key]]=dict(subset=subset,source=u['path'],host=e['host'],signature=e['signature'],
                                      line=e['line'],direct_evidence=e['local'],external=e['external'],targets=sorted(matched))
        counts.update(subtotal)
        rows.append(dict(sha=u['sha'],project=u['project'],baseline=len(group),**dict(subtotal)))
    assert sum(counts.values())==510 and len(gt_results)==6
    return dict(registry_version=247,baseline=sum(counts.values()),counts=dict(counts),gt=gt_results,units=rows)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    args=p.parse_args()
    results=count(args.cache)
    path=HERE/'results.json'
    if path.exists():
        assert path.read_bytes()==encoded(results)
    else:
        path.write_bytes(encoded(results))
    print(results['counts'],{k:v['subset'] for k,v in results['gt'].items()})
