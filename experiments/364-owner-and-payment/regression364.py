"""Rebuild the 363 panel through both normal scan modes, using only archived receipts."""
import argparse
import gzip
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'363-semantic-first'
sys.path.insert(0,str(PREV))
from panel import ROOT, table, canonical, digest, read, write, cli, panel


def manifest():
    main, held = [read(p/'manifest.json') for p in (PREV,PREV/'holdout')]
    return dict(experiment=364, question='已验证的合约 owner 和本次出资能否覆盖同一决定？',
                registry_version=main['registry_version'],cohort_revision=main['cohort_revision'],
                cohort_sha256=main['cohort_sha256'],source_index=main['source_index'],
                source_index_sha256=main['source_index_sha256'],solver=main['solver'],
                model=main['model'],prompts_sha256=main['prompts_sha256'],budget=dict(new_requests=0),
                detectors=main['detectors'],entries=[dict(profile=r['profile'],entry=r['entry'])
                    for study in (PREV,PREV/'holdout')
                    for r in json.loads(gzip.decompress((study/'panel.json.gz').read_bytes()))],
                profiles=main['profiles']|held['profiles'],
                baselines={str((p/'panel.json.gz').relative_to(ROOT)):digest((p/'panel.json.gz').read_bytes())
                           for p in (PREV,PREV/'holdout')},
                scoring='复用 363 的 20 个入口及冻结源码，以完整 site/effect/kind/operands 配对；同根因 GT 去重。')


def scans(work):
    lock=read(HERE/'manifest.json')
    assert lock==manifest()
    profiles=table()
    cache=work/'cache'
    cache.mkdir(parents=True,exist_ok=True)
    panel.receipt_cache(cache)
    for study in (PREV,PREV/'holdout'):
        shutil.copytree(study/'receipts',cache,dirs_exist_ok=True)
    def run(name):
        profile=profiles[name]
        assert digest(canonical(profile))==lock['profiles'][name]
        base=work/name
        tree=base/'source'
        settings=dict(profile['settings'])
        config=dict(production=[],dependencies=[],remappings=settings.pop('remappings',[]),
                    compiler_settings=settings,dependency_only_sections=profile['sections'])
        for unit in profile['sources']:
            target=tree/unit['path']
            assert target.resolve().is_relative_to(tree.resolve())
            target.parent.mkdir(parents=True,exist_ok=True)
            payload=cli.source(unit['sha256'],unit.get('source_path'))
            assert digest(payload)==unit['sha256']
            target.write_bytes(payload)
            config['production' if unit['role']=='production' else 'dependencies'].append(unit['path'])
        write(base/'config.json',config)
        binary=ROOT/profile['compiler']['path']
        assert digest(binary.read_bytes())==profile['compiler']['sha256']
        compiler=binary.parent
        if not (compiler/'index.js').exists():
            compiler=base/'compiler.cjs'
            compiler.write_text('module.exports=require('+json.dumps(str(ROOT/'Scanner/node_modules/solc/wrapper'))+
                                ')(require('+json.dumps(str(binary))+'));')
        for mode in ('semantic-first','default'):
            out=base/mode
            cmd=[sys.executable,'-m','scanner','scan',str(tree),'--config',str(base/'config.json'),
                 '--solc-js',str(compiler),'--cache',str(cache),'--detectors',','.join(lock['detectors']),
                 '--output',str(out)]
            if mode=='semantic-first':
                cmd.append('--semantic-first')
            result=subprocess.run(cmd,cwd=ROOT/'Scanner',capture_output=True,text=True)
            if result.returncode not in (0,2) or not (out/'report.json').exists():
                raise RuntimeError(f'{name} {mode}: {result.stderr[-2000:]}')
            print(name,mode,flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(run,sorted(lock['profiles'],key=lambda p: (not ('maia' in p or 'stader' in p),p))))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('work',type=Path)
    ap.add_argument('--freeze',action='store_true')
    args=ap.parse_args()
    if args.freeze:
        write(HERE/'manifest.json',manifest())
    else:
        scans(args.work.resolve())
