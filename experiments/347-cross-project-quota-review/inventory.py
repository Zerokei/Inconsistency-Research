"""Select frozen alerts by actor and operation, without consulting names or GT labels."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import gzip
import json
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
BASE = EX/'344-dev10-full-retest'
DEV = EX/'346-account-quota-settlement'
sys.path.insert(0,str(BASE))
from run_cohort import canonical, digest, profile_table, read, source, write


def panel(work=None):
    artifacts = read(BASE/'artifacts.json')
    for f in ('alerts.jsonl.gz','results.json'):
        assert digest((BASE/f).read_bytes())==artifacts[f]
    rows = [json.loads(line) for line in gzip.open(BASE/'alerts.jsonl.gz')]
    ranking = read(BASE/'results.json')['ranking']
    project = {r['profile']:r['project'] for r in ranking}
    excluded = {n for n,p in project.items() if p.startswith('Maia DAO')}
    others = [r for r in rows if r['profile'] not in excluded]
    groups = defaultdict(list)
    for r in others:
        op = r['operands']
        if op['object']=='U' and (r['kind']=='ledger credit' or
                r['kind']=='destination' and op['scope'][-1]=='S'):
            groups[r['profile']].append(r)
    profiles = {f'{job}--{n}':p for (job,n),p in profile_table().items()}
    loads = [0]*4
    all_rows = []
    for name,items in sorted(groups.items(),key=lambda kv:(-len(kv[1]),kv[0])):
        batch=min(range(len(loads)),key=loads.__getitem__)
        loads[batch]+=len(items)
        profile = profiles[name]
        if work:
            tree=work/'source'/name
            for unit in profile['sources']:
                path=tree/unit['path']
                assert path.resolve().is_relative_to(tree.resolve())
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(source(unit['sha256'],unit.get('source_path')))
        for x in items:
            i,j=map(int,x['alert_id'].split('/')[-2:])
            ent=x['entry']
            all_rows.append(dict(id=x['alert_id'],profile=name,project=project[name],batch=batch,
                         family=x['family'],host=ent['host'],signature=ent['signature'],entry_file=ent['file'],
                         entry_line=ent['line'],site=x['site'][:3],sha256=x['decision_sha256'],gt=x['verified_gt']))
    if work:
        for b in range(4):
            v=[r for r in all_rows if r['batch']==b]
            write(work/f'batch{b}.json',v)
            (work/f'batch{b}.txt').write_text('\n'.join(f"{r['id']} {r['family']} {r['host']}.{r['signature']} {r['entry_file']}:{r['entry_line']} -> {r['site'][0]}:{r['site'][1]}" for r in v))
    return ranking, excluded, others, all_rows


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('work',type=Path)
    args=parser.parse_args()
    ranking,excluded,others,rows=panel(args.work)
    print('excluded',sorted(excluded),'other profiles',len(ranking)-len(excluded),'alerts',len(others),
          'panel',len(rows),Counter(x['family'] for x in rows))
    for b in range(4):
        print(b,Counter(x['project'] for x in rows if x['batch']==b))
