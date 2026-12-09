"""Recompile the registered panel with the normal Scanner entry point and frozen receipts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / '363-semantic-first'
sys.path.insert(0, str(PREVIOUS))
from panel import ROOT, canonical, cli, digest, panel, read, table, write


def prepare_cache(cache):
    cache.mkdir(parents=True, exist_ok=True)
    panel.receipt_cache(cache)
    for study in (PREVIOUS, PREVIOUS / 'holdout'):
        shutil.copytree(study / 'receipts', cache, dirs_exist_ok=True)


def scan(name, profile, lock, work):
    pin = lock['profiles'][name]
    assert digest(canonical(profile)) == pin['profile_sha256']
    base = work / name
    tree = base / 'source'
    settings = dict(profile['settings'])
    config = dict(production=[], dependencies=[], remappings=settings.pop('remappings', []),
                  compiler_settings=settings, dependency_only_sections=profile['sections'])
    for unit in profile['sources']:
        target = tree / unit['path']
        assert target.resolve().is_relative_to(tree.resolve())
        target.parent.mkdir(parents=True, exist_ok=True)
        source = cli.source(unit['sha256'], unit.get('source_path'))
        assert digest(source) == unit['sha256']
        target.write_bytes(source)
        config['production' if unit['role']=='production' else 'dependencies'].append(unit['path'])
    write(base / 'config.json', config)
    binary = ROOT / profile['compiler']['path']
    assert digest(binary.read_bytes()) == profile['compiler']['sha256']
    compiler = binary.parent
    if not (compiler / 'index.js').is_file():
        compiler = base / 'compiler.cjs'
        compiler.write_text('module.exports=require(' + json.dumps(str(ROOT / 'Scanner/node_modules/solc/wrapper')) +
                            ')(require(' + json.dumps(str(binary)) + '));')
    out = base / 'scan'
    command = [sys.executable, '-m', 'scanner', 'scan', str(tree), '--config', str(base / 'config.json'),
               '--solc-js', str(compiler), '--cache', str(work / 'cache'),
               '--detectors', ','.join(lock['detectors']), '--output', str(out)]
    result = subprocess.run(command, cwd=ROOT / 'Scanner', capture_output=True, text=True)
    if result.returncode not in (0, 2):
        raise RuntimeError(f'{name}: {result.stderr[-2000:]}')
    report = read(out / 'report.json')
    assert report['compiler'] == pin['compiler'] and report['config_sha256'] == pin['config_sha256']
    assert digest(canonical(report['sources'])) == pin['source_manifest_sha256']
    assert report['run_config']['authorization_graph']['proposal_questions_sha256'] == lock['questions_sha256']
    print(name, result.returncode, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('work', type=Path, help='separate working directory for the compiled projects')
    args = parser.parse_args()
    work = args.work.resolve()
    lock = read(HERE / 'manifest.json')
    assert digest((ROOT / lock['source_index']).read_bytes()) == lock['source_index_sha256']
    prepare_cache(work / 'cache')
    profiles = table()
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = [executor.submit(scan, name, profiles[name], lock, work) for name in lock['profiles']]
        for future in futures:
            future.result()
