"""Run the frozen paper configurations offline, retaining paired production CLI outputs."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import argparse
import sys

HERE=Path(__file__).resolve().parent
EX=HERE.parent
sys.path.insert(0,str(EX/'360-scoped-authorization-bases'))
from panel360 import cli, canonical, digest, panel, read, write

def lock_panel():
    if (HERE/'manifest.json').exists():
        return
    previous=read(EX/'360-scoped-authorization-bases'/'manifest.json')
    profile_file=cli.ROOT/cli.LOCK['source_profiles']
    profiles={f'{n}--{i}':digest(canonical(p)) for (n,i),p in cli.profile_table().items()}
    assert len(profiles)==100 and digest(profile_file.read_bytes())==cli.LOCK['source_profiles_sha256']
    inputs=[profile_file,cli.ROOT/'datasets/manifest.json',cli.ROOT/cli.LOCK['cohort'],
            EX/'344-dev10-full-retest'/'results.json',EX/'344-dev10-full-retest'/'runs.json.gz',
            EX/'348-stratified-authorization-review'/'sample.json',EX/'348-stratified-authorization-review'/'decisions.json',
            EX/'360-scoped-authorization-bases'/'results.json',EX/'359-three-project-alert-review'/'rows.json',
            EX/'361-other-project-fp-review'/'results.json']
    write(HERE/'manifest.json',dict(experiment=362, registry_version=previous['registry_version'],
        cohort_sha256=previous['cohort_sha256'],cohort_revision=previous['cohort_revision'], profiles=profiles,
        baseline=previous['implementation_sha256'],solver=previous['solver_sha256'],detectors=previous['detectors'],
        model=previous['model'],inputs={str(p.relative_to(cli.ROOT)):digest(p.read_bytes()) for p in inputs},
        question='真实操作的所有者、执行者和指定对象能否在公共语义层绑定，再按同一规则校验受保护决定？',
        scoring='全部配置逐决定计算报警，同根因 GT 复用冻结见证，已裁误报和总报警分列。两版使用相同源码、编译设置、模型回执。',budget=dict(configurations_per_full_run=100,online_requests=0)))
    write(HERE/'checkpoint.json',dict(stage='baseline',profiles=0,total=100))

def scan(work,names=(),workers=3,reuse=()):
    lock_panel()
    lock=read(HERE/'manifest.json')
    impl=cli.implementation()
    target=work/impl
    target.mkdir(parents=True,exist_ok=True)
    cache=target/'cache'
    panel.receipt_cache(cache)
    table={f'{n}--{i}':p for (n,i),p in cli.profile_table().items()}
    assert set(table)==set(lock['profiles'])
    def one(n):
        p=table[n]
        assert digest(canonical(p))==lock['profiles'][n]
        folder=target/n
        if not (folder/'out/report.json').exists():
            other=next((r/impl/n for r in reuse if (r/impl/n/'out/report.json').exists()),None)
            if other and not folder.exists():
                folder.symlink_to(other, target_is_directory=True)
        folder.mkdir(exist_ok=True)
        if (folder/'out/report.json').exists():
            out,missing=cli.pack(folder/'out'),read(folder/'packets.json')
        else:
            out,missing=cli.compile_profile(n,p,cache,folder)
        cli.baseline.validate_profile(out,p,dict(implementation_sha256=impl))
        return n, len(out['items']), len(missing)
    results={}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(one,n):n for n in (names or sorted(table))}
        for f in as_completed(futures):
            n,raw,missing=f.result()
            results[n]=dict(alerts=raw,missing=missing)
            print(len(results),n,raw,missing,flush=True)
    write(target/('summary.json' if not names else 'focus.json'),results)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--work',type=Path,required=True)
    ap.add_argument('--reuse',nargs='*',type=Path,default=[])
    ap.add_argument('--focus',nargs='*',default=[])
    ap.add_argument('--workers',type=int,default=3)
    a=ap.parse_args()
    scan(a.work.resolve(),a.focus,a.workers,a.reuse)
