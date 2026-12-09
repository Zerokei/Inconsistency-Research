"""Recompile complete hosts, dispatch only locked neutral questions, then replay offline."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent/'368-authorization-rule-alignment'
sys.path.insert(0, str(ROOT/'Scanner'))
runner = runpy.run_path(str(HERE.parent/'367-typed-authorization-graph/run.py'))
canonical, digest, read, write = (runner[k] for k in ('canonical','digest','read','write'))
from scanner.authorization.semantic_front import CREDIT, DEBIT, OPERATION_AUTHORITY
from scanner.review import DEC_MODEL, DEC_VERSION

STAX = 'deployment-d13bd8f265f0de00--1'
MINTER = 'deployment-d272d460725f31cd--1'
GFA = 'deployment-cc67fa8645d21fcd--1'
VADER = 'formal-c4-vader-2021-04-production-v2--1'
SHADOW = 'deployment-ff6aff6949efa506--1'
FIXTURE = 'fee-control'
PANEL = {STAX:['notifyRewardAmount','migrateStake'], MINTER:['mintTo','vaultInAndCall'],
         GFA:['setReward'], VADER:['lockUnits'], SHADOW:['transfer'], FIXTURE:['pay']}
FAMILIES = 'C1,C2,E1,E2,E3'


def capture():
    # Record the normal Scanner questions during an offline enumeration, without altering answers.
    from scanner.authorization.decider import CreditDecider
    from scanner.__main__ import main
    from scanner.routing_review import request_bytes
    original = CreditDecider.binary
    requests = {}
    def record(self, context, questions):
        answer = original(self, context, questions)
        if questions in (OPERATION_AUTHORITY, CREDIT, DEBIT):
            body = dict(model=DEC_MODEL, state=context, questions=questions)
            requests[digest(request_bytes('decider',body))] = body
        return answer
    CreditDecider.binary = record
    destination = Path(sys.argv.pop(2))
    sys.argv[1] = 'scan'
    status = main()
    write(destination, requests)
    return status


def freeze():
    profiles = runner['table']()
    old = read(BASE/'manifest.json')
    lock = dict(experiment=369, registry_version=old['registry_version'], cohort_revision=old['cohort_revision'],
                cohort_sha256=old['cohort_sha256'], source_index=old['source_index'],
                source_index_sha256=old['source_index_sha256'], baseline_archive_sha256=digest((BASE/'scanner.tar.gz').read_bytes()),
                profiles={n:digest(canonical(profiles[n])) for n in PANEL if n!=FIXTURE},
                fixture_sha256=digest((HERE/'FeeSchedule.sol').read_bytes()), panel=PANEL,
                detectors=FAMILIES, question='受维护的 caller 身份是否授权本次操作的决定位？',
                prompt_sha256=digest(canonical(OPERATION_AUTHORITY)), model=DEC_MODEL, response_model=DEC_VERSION,
                budget=dict(max_unique_requests=32,parallel=3), scoring='选定入口，按源位置、同一决定位和原同根因见证配对；手续费对照核验角色 B。')
    if (HERE/'manifest.json').exists():
        assert read(HERE/'manifest.json') == lock
    else:
        write(HERE/'manifest.json', lock)
    return profiles


def compile_panel(work, phase):
    profiles = freeze()
    cache = work/'cache'
    runner['prepare_cache'](cache)
    if phase in ('before', 'after'):
        for receipt in (HERE/'receipts').glob('*/*.json'):
            # Both versions receive identical account-write answers.
            if phase=='after' or read(receipt)['request']['questions'] in (CREDIT, DEBIT):
                target = cache/receipt.parent.name/receipt.name
                target.parent.mkdir(exist_ok=True)
                shutil.copyfile(receipt,target)
    if phase=='before':
        package = work/'baseline'
        package.mkdir(exist_ok=True)
        with tarfile.open(BASE/'scanner.tar.gz') as tar:
            tar.extractall(package,filter='data')
    else:
        package = ROOT/'Scanner'
    env = dict(os.environ,PYTHONPATH=str(package),NODE_PATH=str(ROOT/'Scanner/node_modules'))
    def one(name):
        base = work/name
        base.mkdir(exist_ok=True)
        if name == FIXTURE:
            args = [str(HERE/'FeeSchedule.sol'),'--solc-js',str(ROOT/'Scanner/node_modules/solc')]
        else:
            p = profiles[name]
            tree = base/'source'
            settings = dict(p['settings'])
            config = dict(production=[], dependencies=[], remappings=settings.pop('remappings', []),
                          compiler_settings=settings, dependency_only_sections=p['sections'])
            for unit in p['sources']:
                target = tree/unit['path']
                assert target.resolve().is_relative_to(tree.resolve())
                target.parent.mkdir(parents=True,exist_ok=True)
                data = runner['cli'].source(unit['sha256'],unit.get('source_path'))
                assert digest(data)==unit['sha256']
                target.write_bytes(data)
                config['production' if unit['role']=='production' else 'dependencies'].append(unit['path'])
            write(base/'config.json', config)
            binary = ROOT/p['compiler']['path']
            assert digest(binary.read_bytes())==p['compiler']['sha256']
            compiler = binary.parent
            if not (compiler/'index.js').is_file():
                compiler = base/'compiler.cjs'
                compiler.write_text('module.exports=require('+json.dumps(str(ROOT/'Scanner/node_modules/solc/wrapper'))+
                                    ')(require('+json.dumps(str(binary))+'));')
            args = [str(tree),'--solc-js',str(compiler),'--config',str(base/'config.json')]
        with TemporaryDirectory(dir=base) as scratch:
            fresh = Path(scratch)/'scan'
            registry = Path(scratch)/'questions.json'
            command = ([sys.executable,str(__file__),'capture',str(registry)] if phase=='enumerate' else
                       [sys.executable,'-m','scanner','scan'])
            result = subprocess.run(command+args+['--detectors',FAMILIES,'--cache',str(cache),'--output',str(fresh)],
                                    cwd=package,env=env, capture_output=True,text=True)
            if result.returncode not in (0,2) or not (fresh/'authorization-graphs.json').is_file():
                raise RuntimeError(f'{phase} {name}: {result.stderr[-1000:]} {result.stdout[-300:]}')
            shutil.copytree(fresh,base/phase,dirs_exist_ok=True)
            if phase=='enumerate':
                registry.replace(base/'questions.json')
        print(phase,name,flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(one,PANEL))


def selected(work, name, phase):
    graph = read(work/name/phase/'authorization-graphs.json')
    for row in graph['entries']:
        if row['entry']['signature'].split('(')[0] in PANEL[name]:
            yield row


def requests(work):
    items = {}
    for name in PANEL:
        registry = read(work/name/'questions.json')
        for row in selected(work,name,'enumerate'):
            for d in row['decisions']:
                for candidate in d.get('policy_guards',[]):
                    key = candidate['review'].get('request_sha256')
                    if key:
                        items[key] = registry[key]
    assert len(items)<=read(HERE/'manifest.json')['budget']['max_unique_requests']
    write(HERE/'requests.json',items)
    write(HERE/'request-lock.json',dict(sha256=digest((HERE/'requests.json').read_bytes()), count=len(items)))
    return items


def fee_writes(work):
    targets = {684: DEBIT, 687: CREDIT}
    rows = list(selected(work,SHADOW,'enumerate'))
    row, = rows
    registry = read(work/SHADOW/'questions.json')
    result = {}
    for write_site in row['semantic_front']:
        if 'effect' not in write_site or write_site['site'][1] not in targets:
            continue
        key = write_site['proposal']['request_sha256']
        body = registry[key]
        assert body['questions']==targets[write_site['site'][1]]
        result[key] = body
    assert len(result)==len(targets)
    write(HERE/'fee-requests.json',result)
    write(HERE/'fee-lock.json',dict(count=len(result), sha256=digest((HERE/'fee-requests.json').read_bytes()),
          scope='ShadowFi.transfer(address,uint256) 的同一笔转记，L684 付款人余额、L687 收款人余额；两版共用。'))


if __name__=='__main__':
    if sys.argv[1]=='capture':
        sys.exit(capture())
    parser=argparse.ArgumentParser()
    parser.add_argument('phase',choices=['before','enumerate','after','requests','fee-writes'])
    parser.add_argument('work',type=Path)
    args=parser.parse_args()
    work=args.work.resolve()
    work.mkdir(exist_ok=True,parents=True)
    if args.phase=='requests':
        print('locked',len(requests(work)))
    elif args.phase=='fee-writes':
        fee_writes(work)
    else:
        compile_panel(work,args.phase)
