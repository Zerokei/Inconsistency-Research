"""Identify identical solver inputs with opposing independently assigned labels."""
import argparse
from collections import defaultdict
from pathlib import Path
from measure362 import BASE, HERE, canonical, cli, controls, digest, identity, read, write


def inventory(load, version):
    labels, roots = controls()
    groups = defaultdict(lambda: {'fp':[], 'gt':[], 'n':0})
    for n in sorted(read(HERE/'manifest.json')['profiles']):
        r=load(version,n)
        for i,j in r['items']:
            entry=r['entries'][i]
            d=entry['decisions'][j]
            k=canonical(identity(entry['entry'],d))
            graph=canonical(d['graph'])
            group=groups[graph]
            group['n']+=1
            stable=dict(profile=n,entry=entry['entry'],kind=d['kind'],site=d['site'],effect=d['effect'])
            if k in labels[n]:
                group['fp'].append(dict(**stable,reviews=sorted(labels[n][k])))
            if k in roots[n]:
                group['gt'].append(dict(**stable,roots=sorted(roots[n][k])))
    return [dict(graph_sha256=digest(g),**v) for g,v in sorted(groups.items()) if v['fp'] and v['gt']]


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--work',type=Path,required=True)
    p.add_argument('--version',default=BASE);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    rows=inventory(lambda f,n:cli.pack(a.work/f/n/'out'),a.version)
    write(a.out,rows)
    print(len(rows),sum(len(g['fp']) for g in rows),len({k for g in rows for r in g['gt'] for k in r['roots']}))
