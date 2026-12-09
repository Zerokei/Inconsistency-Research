"""Recompile the frozen corpus. Capture missing requests at the Scanner transport boundary."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EX = HERE.parent
sys.path.insert(0, str(ROOT / 'Scanner'))
from scanner.review import DEC_MODEL, DEC_VERSION, atomic
from scanner.routing_review import request_bytes
from scanner.source import canonical, digest

def study(number):
    folder, = EX.glob(f'{number}-*')
    return folder

def read(path):
    with (gzip.open(path, 'rt') if path.suffix == '.gz' else path.open()) as f:
        return json.load(f)

def write(path, obj):
    data = (json.dumps(obj, ensure_ascii=False, indent=None if path.suffix == '.gz' else 2) + '\n').encode()
    atomic(path, gzip.compress(data, mtime=0) if path.suffix == '.gz' else data)

def seed(cache):
    # The old importer restores noncanonical wire ordering of legacy receipts.
    runner = runpy.run_path(str(study(367) / 'run.py'))
    runner['prepare_cache'](cache)
    sources = Counter()
    for number in (336,338,344,349,363,369):
        for path in sorted(study(number).rglob('*' + '.json')):
            if len(path.stem) != 64 or len(path.parent.name) != 64:
                continue
            packet = read(path)
            if packet.get('request', {}).get('model') != DEC_MODEL:
                continue
            assert packet['wire_sha256'] == path.stem
            assert digest(canonical(packet['request'])) == path.parent.name
            if packet['response']['model'] != DEC_VERSION:
                continue
            dest = cache / path.parent.name / path.name
            if dest.exists():
                assert read(dest)['response'] == packet['response']
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, dest)
            sources[str(number)] += 1
    return dict(sources)

def capture():
    from scanner.authorization import decider
    from scanner.__main__ import main
    original = decider.ask
    missing = {}
    def observed(stage, body, cache, live):
        answer, log = original(stage, body, cache, live)
        if log.get('status') == 'missing_receipt':
            assert stage == 'decider' and body['model'] == DEC_MODEL
            key = digest(request_bytes(stage, body))
            assert missing.setdefault(key, body) == body
        return answer, log
    decider.ask = observed
    dest = Path(sys.argv[2])
    sys.argv = [sys.argv[0], *sys.argv[3:]]
    try:
        return main()
    finally:
        write(dest, missing)

def run(args):
    old = read(study(344) / 'manifest.json')
    lock = read(study(362) / 'manifest.json')
    index = ROOT / old['source_profiles']
    assert digest(index.read_bytes()) == old['source_profiles_sha256']
    profiles = {f'{name}--{i}': p for name,b in read(index).items() for i,p in enumerate(b['profiles'],1)}
    assert len(profiles) == 100 and set(profiles) == set(lock['profiles'])
    work = args.work.resolve()
    cache = work / 'cache'
    work.mkdir(parents=True, exist_ok=True)
    owner = Path(subprocess.check_output(['git','rev-parse','--path-format=absolute','--git-common-dir'],
                                        cwd=ROOT,text=True).strip()).parent
    modules = next(base / 'Scanner/node_modules' for base in (ROOT,owner) if (base/'Scanner/node_modules/solc/wrapper.js').exists())
    if not (work / 'seed.json').exists():
        sources = seed(cache)
        write(work/'seed.json', dict(sources=sources, receipts=len(list(cache.glob('*/*.json')))))
    states = runpy.run_path(str(study(343) / 'run.py'))['normal_configuration']
    expected = read(study(369) / 'results.json')['implementation_sha256']
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', NODE_PATH=str(modules))
    def scan(name):
        archive = HERE / args.phase / (name + '.json.gz')
        if archive.exists():
            return 'cached'
        profile = profiles[name]
        assert digest(canonical(profile)) == lock['profiles'][name]
        binary = next(b / profile['compiler']['path'] for b in (ROOT,owner) if (b / profile['compiler']['path']).is_file())
        assert digest(binary.read_bytes()) == profile['compiler']['sha256']
        with TemporaryDirectory(dir=work) as temp:
            base = Path(temp)
            tree = base / 'source'
            settings = dict(profile['settings'])
            config = dict(production=[], dependencies=[], remappings=settings.pop('remappings',[]),
                          compiler_settings=settings, dependency_only_sections=profile['sections'])
            for unit in profile['sources']:
                h = unit['sha256']
                data = (ROOT / unit['source_path']).read_bytes() if unit.get('source_path') else gzip.decompress(
                    (study(303)/'sources'/h[:2]/(h+'.gz')).read_bytes())
                assert digest(data) == h
                target = tree / unit['path']
                assert target.resolve().is_relative_to(tree)
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(data)
                config['production' if unit['role']=='production' else 'dependencies'].append(unit['path'])
            write(base/'config.json', config)
            compiler = binary.parent
            if not (compiler/'index.js').is_file():
                compiler = base/'compiler.cjs'
                compiler.write_text('module.exports=require('+json.dumps(str(modules/'solc/wrapper'))+')' +
                                    '(require('+json.dumps(str(binary))+'));')
            extra = []
            if name == old['instance_profile']:
                state, proof = states(base,tree)
                assert proof == old['instance_evidence']
                extra = ['--instance-state', str(state)]
            packet_file = base/'missing.json.gz'
            out = base/'out'
            cmd = [sys.executable, str(HERE/'backtest.py'), 'capture', str(packet_file), 'scan', str(tree),
                   '--config', str(base/'config.json'), '--solc-js', str(compiler), '--cache',str(cache),
                   '--detectors',','.join(old['detectors']), *extra, '--output', str(out)]
            proc = subprocess.run(cmd, cwd=ROOT/'Scanner',env=env,capture_output=True,text=True)
            if proc.returncode not in (0,2) or not (out/'authorization-graphs.json').exists():
                if not packet_file.exists():
                    raise RuntimeError(f'{name}: {proc.stderr[-2000:]}')
                missing = read(packet_file)
                write(work/args.phase/(name+'.json.gz'),missing)
                write(archive,dict(error=proc.stderr,exit_code=proc.returncode,
                                   missing_types={k:next(iter(b['questions'])) for k,b in missing.items()}))
                return f'CLI error ({proc.returncode})'
            report = read(out/'report.json')
            assert report['implementation_sha256'] == expected and report['compiler'] == profile['compiler']['version']
            assert report['config_sha256'] == digest(canonical(config))
            assert report['run_config']['authorization_graph']['semantic_decider'] == 'source-proposals/v3'
            assert report['run_config']['mode'] == 'offline' and report['run_config']['detectors'] == old['detectors']
            assert not report['fixture_sha256']
            graph = read(out/'authorization-graphs.json')
            missing = read(packet_file)
            assert set(missing) == {q['request_sha256'] for q in graph['semantic_requests'] if q['choice'] is None}
            write(work/args.phase/(name+'.json.gz'),missing)
            write(archive, dict(report=report,graph=graph,missing_types={k:next(iter(b['questions'])) for k,b in missing.items()}))
            return len(missing)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = {pool.submit(scan,name):name for name in (args.profiles or sorted(profiles))}
        for i,f in enumerate(as_completed(jobs),1):
            print(i,jobs[f],f.result(),flush=True)

if __name__ == '__main__':
    if sys.argv[1:2] == ['capture']:
        sys.exit(capture())
    parser = argparse.ArgumentParser()
    parser.add_argument('--work',type=Path,default=Path('/tmp/exp370-cache'))
    parser.add_argument('--phase',default='offline')
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('profiles',nargs='*')
    run(parser.parse_args())
