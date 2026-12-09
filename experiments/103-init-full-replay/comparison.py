"""Compute differences and the project-level development-set exclusion."""
from score import OLD, HERE, FIRST, read

def compare():
    oracle=read(OLD/'oracle.json')
    initial=read(OLD/'matrix.json')
    sites={i['taskKey']:e['project'] for e in read(OLD/'syntax-fix/entries.json') for i in e['instances']}
    dev={sites[x['taskKey']] for x in read(FIRST/'oracle.json').values()}
    registry_projects=set(read(OLD/'syntax-fix/scope.json')['projects'])
    heldout=registry_projects-dev
    ref={(r['case_id'],r['finding_id']):r['mechanism'] for r in oracle}
    eligible={k for k in ref if any((r['case_id'],r['finding_id'])==k and r['project'] in heldout for r in oracle)}
    rows=read(HERE/'alarm-matrix.json')
    scores=read(HERE/'scores.json')
    out={}
    for arm in ('99','first','final'):
        keep=[r for r in rows if r['arm']==arm and sites[r['task']] in heldout]
        tp={tuple(f) for r in keep for f in r['findings']}
        assert tp<=eligible
        fp={tuple(f) for r in keep for f in r['unmatched']}
        out[arm]=dict(tp=len(tp),fp=len(fp),fn=len(eligible-tp),precision=len(tp)/(len(tp)+len(fp)) if tp or fp else None,recall=len(tp)/len(eligible))
    print('Held-out projects',len(heldout),'excluded',sorted(dev),'findings',len(eligible),'metrics',out)
    for prev in ('99','first'):
        a=scores[prev];b=scores['final']
        for field in ('findings','unmatched'):
            x=set(map(tuple,a[field]));y=set(map(tuple,b[field]))
            if field=='findings':
                fmt=lambda s:sorted({ref[t] for t in s})
            else:
                fmt=lambda s:sorted(s)
            print(prev,field,'added',len(y-x),fmt(y-x),'lost',len(x-y),fmt(x-y))
if __name__=='__main__':
    compare()
