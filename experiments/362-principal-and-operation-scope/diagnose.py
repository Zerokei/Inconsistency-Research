"""Partition each reported D by the satisfiability of its existing B edges."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from cohort import HERE, cli, read, write
from measure362 import BASE, canonical, controls
from panel360 import identity
from scanner.authorization.rule import classify


def coverage(graph):
    d, = graph['decisions']
    if not graph['bases']:
        return 'no_basis'
    predicates=[]
    terms=list(graph['terms'])
    def append(op, args):
        i=len(terms);terms.append([op,*args]);return i
    for b in graph['bases']:
        if b['slot'] != d['slot'] or len(b['scope'])!=len(d['scope']):
            continue
        terms_match=[append('eq', pair) for pair in zip(b['scope'],d['scope'])]
        terms_match.append(append('eq',(b['bound'],d[b['axis']])))
        predicates.append(append('and', [*terms_match,*b['when']]))
    if not predicates:
        return 'no_compatible_scope'
    # The original alert already supplies the uncovered successful valuation.
    # Ask whether any successful valuation also has a matching, enabled basis.
    covered = append('or',predicates)
    q=dict(terms=terms,path=[*graph['path'],covered],decisions=[],bases=[])
    return 'partly_covered' if classify(q)['feasible'] else 'basis_never_covers'


def diagnose(work):
    labels, roots=controls()
    def one(n):
        run=cli.pack(work/BASE/n/'out')
        counts=Counter()
        reviewed=Counter()
        gt=Counter()
        groups=Counter()
        obligations=[]
        for i,j in run['items']:
            entry=run['entries'][i]
            d=entry['decisions'][j]
            k=canonical(identity(entry['entry'],d))
            status=coverage(d['graph'])
            obligations.append([i,j,status,sorted(roots[n].get(k,()))])
            counts[status]+=1
            reviewed[status]+=bool(k in labels[n])
            gt[status]+=bool(k in roots[n])
            groups[status,d['kind'],d['influence']['mode']]+=1
        return n,dict(counts=counts,confirmed_fp=reviewed,registered_witness_rows=gt,
                      rows=obligations,groups=[[*group,v] for group,v in sorted(groups.items())])
    with ThreadPoolExecutor(max_workers=4) as pool:
        result=dict(pool.map(one, sorted(read(HERE/'manifest.json')['profiles'])))
    write(HERE/'diagnosis.json',result)
    for name in ('counts','confirmed_fp','registered_witness_rows'):
        print(name,sum((Counter(p[name]) for p in result.values()),Counter()),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--work',type=Path,required=True)
    diagnose(p.parse_args().work)
