"""Freeze the reviewed decisions and their comparator witnesses before the new run."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
sys.path.insert(0,str(EX/'352-transfer-rule-scope'))
from review import cli, read, write, digest, canonical

def identity(entry, d):
    return dict(entry=entry, **{k:d[k] for k in ('family','kind','site','effect','operands')})

def freeze(old_runs):
    old = EX/'356-account-claim-checkpoint'
    audit = EX/'357-decision-and-basis-review'
    base = read(old/'manifest.json')
    roots = read(old/'results.json')['gt_dev10']
    chosen = {k:roots[k] for k in ('18','23','55','95','31','72','110','4','8','166')}
    targets = {r['profile']:identity(r['entry'],r['decision']) for r in read(audit/'evidence.json')[:3]}
    profiles = sorted(set(targets) | {w['profile'] for rows in chosen.values() for w in rows})
    before = {}
    for name in profiles:
        r = cli.pack(old_runs/name/'out')
        assert r['implementation']==base['implementation_sha256']
        before[name] = dict(sources=r['sources'],config=r['config'],compiled=r['compiled'],
            alerts=[identity(r['entries'][i]['entry'],r['entries'][i]['decisions'][j]) for i,j in r['items']])
    write(HERE/'baseline.json',before)
    write(HERE/'selection.json',dict(targets=targets,roots=chosen))
    write(HERE/'manifest.json',dict(experiment=358,version='1.0.0.dev17',registry_version=412,
        cohort_revision=2,cohort_sha256=read(audit/'manifest.json')['cohort_sha256'],
        prior_implementation=base['implementation_sha256'],profiles={n:base['profiles'][n] for n in profiles},
        question='生成 D 需说明 caller 的输入、身份或入口触发如何作用到该项受保护决定',
        scoring='先精确匹配已裁 FP，再核对独立根因 TP；固定收款的代扣允许在同入口同效果重定位到原付款账户。另计新旧报警行。',
        budget=dict(compiled_profiles=len(profiles),online_requests=0),detectors=base['detectors'],model=base['model'],
        inputs={str(p.relative_to(cli.ROOT)):digest(p.read_bytes()) for p in
            (old/'results.json',audit/'evidence.json',cli.ROOT/'datasets/manifest.json',HERE/'baseline.json',HERE/'selection.json')}))
    write(HERE/'checkpoint.json',dict(stage='selected',profiles=len(profiles),fp=len(targets),tp=len(chosen)))
if __name__=='__main__':
    freeze(Path(sys.argv[1]))
