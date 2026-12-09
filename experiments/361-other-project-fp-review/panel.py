"""Reconcile the existing dev18 control configurations and recompile the signed-terms stratum."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
BASE = EX/'360-scoped-authorization-bases'
OLD = EX/'348-stratified-authorization-review'
sys.path.insert(0,str(BASE))
from panel360 import cli, canonical, digest, read, write, panel
from scanner.authorization.rule import classify

FIELDS = ('entry','family','kind','site','operands')


def identity(d):
    return {k:d[k] for k in FIELDS}


@lru_cache
def labeled():
    samples = {s['id']:s for s in read(OLD/'sample.json')}
    archived=EX/'344-dev10-full-retest'
    runs_file=archived/'runs.json.gz'
    assert digest(runs_file.read_bytes())==read(archived/'artifacts.json')[runs_file.name]
    runs=read(runs_file)
    result=[]
    for d in read(OLD/'decisions.json'):
        if d['status']!='fp': continue
        s=samples[d['id']]
        name,i,j=d['id'].split('/')
        original=runs[name]['entries'][int(i)]['decisions'][int(j)]
        assert digest(canonical(original))==s['sha256']
        result.append(dict(**s,effect=original['effect'],review=d))
    return result


def freeze():
    before = read(BASE/'manifest.json')
    reviewed = set(r['id'].split('/')[0] for r in read(EX/'359-three-project-alert-review'/'rows.json'))
    background = sorted(set(before['profiles'])-reviewed)
    signed = [s for s in labeled() if s['review'].get('authority_form')=='signed_terms']
    chosen = {s['id'].split('/')[0] for s in signed} | set(background)
    table = cli.profile_table()
    profiles = {}
    for name in sorted(chosen):
        job,i=name.rsplit('--',1)
        p=table[job,int(i)]
        profiles[name]=digest(canonical(p))
    inputs = [BASE/'manifest.json',BASE/'results.json',OLD/'manifest.json',OLD/'sample.json',OLD/'decisions.json',
              EX/'344-dev10-full-retest'/'runs.json.gz', cli.ROOT/read(OLD/'manifest.json')['source_profiles'],
              EX/'359-three-project-alert-review'/'rows.json',cli.ROOT/'datasets/manifest.json']
    assert before['implementation_sha256'] == cli.implementation() and len(background)==9 and len(signed)==7
    write(HERE/'manifest.json',dict(experiment=361,version=before['version'],
         registry_version=before['registry_version'],cohort_revision=before['cohort_revision'],
         cohort_sha256=before['cohort_sha256'],implementation_sha256=before['implementation_sha256'],
         solver_sha256=before['solver_sha256'],detectors=before['detectors'],model=before['model'],
         question='原三项目之外，哪些已裁误报仍在当前默认结果中反复出现？持有人签署的额度指令有多少真实例子？',
         background=background,signed=[s['id'] for s in signed],profiles=profiles,
         selection='360 的其余九配置交叉匹配 348 已裁 FP，再取 348 全部 signed_terms 已裁 FP 的登记源码配置。',
         scoring='按配置、完整入口、效果序号、家族、决定位、源码字节区间与操作数匹配，逐项独立求解。同配置同一位置的其他决定单列。',
         budget=dict(existing_dev18_profiles=9,new_profiles=len(chosen-set(background)),online_requests=0),
         inputs={str(p.relative_to(cli.ROOT)):digest(p.read_bytes()) for p in inputs}))
    write(HERE/'checkpoint.json',dict(stage='selected',background=9,signed=7))


def run(work,reuse):
    lock=read(HERE/'manifest.json')
    for p,sha in lock['inputs'].items():
        assert digest((cli.ROOT/p).read_bytes())==sha,p
    impl=lock['implementation_sha256']
    assert cli.implementation()==impl
    old_manifest=read(OLD/'manifest.json')
    assert digest((cli.ROOT/old_manifest['source_profiles']).read_bytes())==old_manifest['source_profiles_sha256']
    work=work.resolve()/impl
    work.mkdir(parents=True,exist_ok=True)
    cache=work/'cache'
    panel.receipt_cache(cache)
    old=labeled()
    prev=read(BASE/'results.json')['projects']
    table=cli.profile_table()

    def compile_one(name):
        slug,i=name.rsplit('--',1)
        p=table[slug,int(i)]
        assert digest(canonical(p))==lock['profiles'][name]
        target=work/name
        if reuse and (reuse/impl/name/'out/report.json').exists():
            target=reuse/impl/name
        target.mkdir(parents=True,exist_ok=True)
        if (target/'out/report.json').exists():
            data,missing=cli.pack(target/'out'),read(target/'packets.json')
        else:
            data,missing=cli.compile_profile(name,p,cache,target)
        cli.baseline.validate_profile(data,p,dict(implementation_sha256=impl))
        entries=data['entries']
        alerts=[(entries[i]['entry'],entries[i]['decisions'][j]) for i,j in data['items']]
        if name in lock['background']:
            assert len(alerts)==prev[name]['after']
        sources={s['path']:s['sha256'] for s in data['sources']}
        def saved(entry,d):
            assert classify(d['graph'])==dict(feasible=True,risk=[True])
            return dict(entry=entry,**{k:d[k] for k in ('family','kind','site','effect','operands','basis_sources','graph','influence')})
        cross=[]
        for s in old:
            if s['id'].split('/')[0]!=name:
                continue
            assert sources[s['site'][0]]==next(u['sha256'] for u in p['sources'] if u['path']==s['site'][0])
            exact=[d for entry,d in alerts if d['effect']==s['effect'] and identity(dict(entry=entry,**d))==identity(s)]
            assert len(exact)<=1
            if exact:
                cross.append(dict(sample=s['id'],project=s['project'],relation=s['review']['relation'],
                                  authority_form=s['review'].get('authority_form'),decision=saved(s['entry'],exact[0])))
        related=[]
        for entry,d in alerts:
            if entry['signature'].startswith('permit(') and d['kind'] in ('allowance update','ledger credit'):
                related.append(saved(entry,d))
        print(name,len(alerts),len(cross),len(related),'missing',len(missing),flush=True)
        return name,dict(alerts=len(alerts),cross=cross,permit=related,
            sources=sources,missing=sorted(missing),receipt_status=dict(Counter(r['status'] for r in data['semantic_requests'])),
            diagnostics=data['diagnostics'],stages={k:v['status'] for k,v in data['stages'].items()})
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(implementation_sha256=impl,projects=dict(pool.map(compile_one,lock['profiles'])))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--work',type=Path,required=True)
    ap.add_argument('--reuse',type=Path)
    args=ap.parse_args()
    if not (HERE/'manifest.json').exists():
        freeze()
    result=run(args.work,args.reuse)
    if (HERE/'results.json').exists():
        assert result==read(HERE/'results.json')
    else:
        write(HERE/'results.json',result)
