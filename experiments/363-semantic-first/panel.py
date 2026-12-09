"""Recompile registered production inputs. Panel labels are used only after the Scanner exits."""
import argparse
import gzip
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREV = HERE.parent / '362-principal-and-operation-scope'
sys.path.insert(0, str(HERE.parent / '360-scoped-authorization-bases'))
from panel360 import cli, panel, canonical, digest, read, write
from scanner.authorization.semantic_front import CREDIT, DEBIT, AUXILIARY, ADMISSION, QUESTIONS
from scanner.review import DEC_MODEL, DEC_VERSION
from scanner.routing_review import request_bytes

CONTROLS = [
    ('formal-c4-backd--1', 'LpGauge', 'userCheckpoint(address)', 'previously reviewed settlement'),
    ('formal-c4-backd--1', 'AmmGauge', 'stakeFor(address,uint256)', 'zero-alert'),
    ('deployment-d13bd8f265f0de00--1', 'StaxLPStaking', 'stake(uint256)', 'zero-alert'),
    ('formal-c4-vader-2021-04-production-v2--1', 'Pools', 'unlockUnits(uint256,address,address)', 'zero-alert'),
]
def table():
    return {f'{slug}--{i}': p for (slug, i), p in cli.profile_table().items()}


def freeze():
    groups = read(PREV/'after-collisions.json')
    keys = sorted({(r['profile'], r['entry']['host'], r['entry']['signature'])
                   for g in groups for r in g['gt'] + g['fp']} | {x[:3] for x in CONTROLS})
    previous = read(PREV/'manifest.json')
    profiles = table()
    manifest = dict(experiment=363, question='语义提议先行，能否区分同图异义的位置？',
        registry_version=previous['registry_version'], cohort_revision=previous['cohort_revision'],
        cohort_sha256=previous['cohort_sha256'], source_index=cli.LOCK['source_profiles'],
        source_index_sha256=cli.LOCK['source_profiles_sha256'],
        profiles={p: digest(canonical(profiles[p])) for p,_,_ in keys},
        detectors=previous['detectors'], solver=previous['solver'], entries=keys, extra_controls=CONTROLS,
        scoring='362 冻结的全部碰撞按入口、具体效果及决定类型配对，补报同入口新增风险。零报警对照不作干净负例。',
        baseline_archive_sha256=digest((PREV/'after-runs.json.gz').read_bytes()),
        collision_sha256=digest((PREV/'after-collisions.json').read_bytes()),
        model=DEC_MODEL,response_model=DEC_VERSION, prompts_sha256=digest(canonical(QUESTIONS)),
        budget=dict(max_unique_requests=240, parallel=4, require_exact_panel=True))
    if (HERE/'manifest.json').exists():
        assert read(HERE/'manifest.json') == json.loads(json.dumps(manifest))
    else:
        write(HERE/'manifest.json', manifest)
        write(HERE/'checkpoint.json', dict(stage='selected',entries=len(keys),profiles=len(manifest['profiles'])))


def compile_all(work, phase, detectors=None, study=HERE):
    lock = read(study/'manifest.json')
    cache = work/('legacy-cache' if phase in ('enumeration', 'fallback') else 'cache')
    cache.mkdir(parents=True, exist_ok=True)
    panel.receipt_cache(cache)
    for f in (study/'receipts').glob('*/*.json') if phase not in ('enumeration', 'fallback') else ():
        dest = cache / f.parent.name / f.name
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(f, dest)
    profiles = table()
    def one(name):
        p = profiles[name]
        assert digest(canonical(p)) == lock['profiles'][name]
        assert name != cli.LOCK['instance_profile']
        base = work/name
        tree = base/'source'
        settings = dict(p['settings'])
        config = dict(production=[], dependencies=[], remappings=settings.pop('remappings',[]),
                      compiler_settings=settings, dependency_only_sections=p['sections'])
        for unit in p['sources']:
            dest = tree/unit['path']
            assert dest.resolve().is_relative_to(tree.resolve())
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(cli.source(unit['sha256'],unit.get('source_path')))
            config['production' if unit['role']=='production' else 'dependencies'].append(unit['path'])
        write(base/'config.json',config)
        binary = ROOT/p['compiler']['path']
        assert digest(binary.read_bytes()) == p['compiler']['sha256']
        package = binary.parent
        if not (package/'index.js').exists():
            package = base/'compiler.cjs'
            package.write_text('module.exports=require('+json.dumps(str(ROOT/'Scanner/node_modules/solc/wrapper'))+
                               ')(require('+json.dumps(str(binary))+'));')
        out = base/phase
        cmd = [sys.executable, str(cli.HERE/'run_cohort.py'), '_scan', str(base/(phase+'-requests.json')),
               'scan',str(tree),'--config',str(base/'config.json'),'--solc-js',str(package),'--cache',str(cache),
               '--detectors',detectors or ','.join(lock['detectors']),'--semantic-first','--output',str(out)]
        res = subprocess.run(cmd,cwd=ROOT/'Scanner',capture_output=True,text=True)
        if res.returncode not in (0,2) or not (out/'report.json').exists():
            raise RuntimeError(f'{name}: {res.stderr[-1800:]}')
        print(phase, name, flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(one,lock['profiles']))


def selected(work, phase, study=HERE):
    lock = read(study/'manifest.json')
    for name in lock['profiles']:
        base = work/name
        targets = {(h,s) for p,h,s in lock['entries'] if p==name}
        data = read(base/phase/'authorization-graphs.json')
        rows = [r for r in data['entries'] if (r['entry']['host'],r['entry']['signature']) in targets]
        assert targets == {(r['entry']['host'],r['entry']['signature']) for r in rows}
        yield name, rows


def prepare(work, study=HERE):
    requests = {}
    for name, rows in selected(work,'enumeration',study):
        packets = read(work/name/'enumeration-requests.json')
        for row in rows:
            for sub in ('semantic_front','semantic_front_empty_array'):
                for item in row.get(sub,[]):
                    if 'proposal' not in item:
                        continue
                    key = item['proposal']['request_sha256']
                    b = packets[key]
                    assert b['questions'] in (CREDIT, DEBIT, ADMISSION) and b['model']==DEC_MODEL
                    assert digest(request_bytes('decider',b)) == key
                    requests[key] = b
    alternatives = {}
    for key,b in requests.items():
        if b['questions'] in (CREDIT, DEBIT):
            alt = dict(b,questions=AUXILIARY)
            alternatives[key] = digest(request_bytes('decider',alt))
    assert len(requests) + len(set(alternatives.values())) <= read(study/'manifest.json')['budget']['max_unique_requests']
    packet = dict(primary=requests, conditional=alternatives)
    if (study/'requests.json').exists():
        assert read(study/'requests.json') == packet
    else:
        write(study/'requests.json', packet)
    write(study/'request-lock.json', dict(sha256=digest((study/'requests.json').read_bytes())))
    print(len(requests),'primary;',len(set(alternatives.values())),'possible followups')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('phase',choices=['freeze','enumeration','prepare','replay','single','fallback'])
    ap.add_argument('work',type=Path)
    a = ap.parse_args()
    if a.phase == 'freeze': freeze()
    elif a.phase == 'prepare': prepare(a.work)
    else: compile_all(a.work.resolve(),a.phase,'E3' if a.phase=='single' else None)
