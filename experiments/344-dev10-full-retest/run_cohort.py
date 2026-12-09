"""Run the released Scanner on the frozen paper profiles. The request recorder only observes cache misses."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
sys.path.insert(0,str(EX/'338-full-decider-replay'))
from pack import baseline, canonical, digest, profile_table, read, request_bytes, source, write
from rescan_cohort import implementation, receipts
from scanner.review import atomic
from scanner.authorization.decider import CONSUMPTION

LOCK = read(HERE/'manifest.json')
PANEL = EX/LOCK['panel']


def original_panel():
    assert digest((PANEL/'artifacts.json').read_bytes()) == LOCK['panel_artifacts_sha256']
    assert digest((PANEL/'runs.json.gz').read_bytes()) == read(PANEL/'artifacts.json')['runs.json.gz']
    data=read(PANEL/'runs.json.gz')
    names=read(PANEL/'manifest.json')
    return {n:data['normal-configuration' if n==LOCK['instance_profile'] else n]
            for n in names['panel']+names['controls']}


def pack(out):
    r=read(out/'report.json')
    assert r['run_config']['mode']=='offline' and r['run_config']['detectors']==LOCK['detectors'] and not r['fixture_sha256']
    return dict(implementation=r['implementation_sha256'],config=r['config_sha256'],compiler=r['compiler'],
                sources=r['sources'],compiled=r['compiled'],diagnostics=r['diagnostics'],run_config=r['run_config'],
                instance_state=r.get('instance_state'),stages={k:{'status':v['status'],'issues':v['issues']}
                for k,v in r['detectors'].items()},items=[[v['graph_entry'],v['graph_decision']]
                for det in r['detectors'].values() for v in det['items']],**read(out/'authorization-graphs.json'))


def record_missing():
    from scanner.authorization import decider
    from scanner.__main__ import main
    raw_ask=decider.ask
    packets={}
    def observed(stage,body,cache,live):
        response,log=raw_ask(stage,body,cache,live)
        if log.get('status')=='missing_receipt':
            key=digest(request_bytes(stage,body))
            assert stage=='decider' and packets.setdefault(key,body)==body
        return response,log
    decider.ask=observed
    target=Path(sys.argv[2])
    sys.argv=[sys.argv[0],*sys.argv[3:]]
    code=main()
    write(target,packets)
    return code


def compile_profile(name,profile,cache,work):
    binary=ROOT/profile['compiler']['path']
    assert digest(binary.read_bytes())==profile['compiler']['sha256']
    tree=work/'source'
    settings=dict(profile['settings'])
    config=dict(production=[],dependencies=[],remappings=settings.pop('remappings',[]),
                compiler_settings=settings,dependency_only_sections=profile['sections'])
    for unit in profile['sources']:
        dest=tree/unit['path']
        assert dest.resolve().is_relative_to(tree.resolve())
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(source(unit['sha256'],unit.get('source_path')))
        config['production' if unit['role']=='production' else 'dependencies'].append(unit['path'])
    write(work/'config.json',config)
    package=binary.parent
    if not (package/'index.js').is_file():
        import json
        package=work/'compiler.cjs'
        wrapper=ROOT/'Scanner/node_modules/solc/wrapper'
        package.write_text('module.exports=require('+json.dumps(str(wrapper))+')(require('+json.dumps(str(binary))+'));')
    options=[]
    if name==LOCK['instance_profile']:
        import importlib.util
        spec=importlib.util.spec_from_file_location('panel343_run',PANEL/'run.py')
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        state,proof=module.normal_configuration(work,tree)
        assert proof==LOCK['instance_evidence']
        options=['--instance-state',str(state)]
    out=work/'out'
    cmd=[sys.executable,str(Path(__file__).resolve()),'_scan',str(work/'packets.json'),'scan',str(tree),
         '--config',str(work/'config.json'),'--solc-js',str(package),'--cache',str(cache),
         '--detectors',','.join(LOCK['detectors']),*options,'--output',str(out)]
    proc=subprocess.run(cmd,cwd=ROOT/'Scanner',capture_output=True,text=True)
    if proc.returncode not in (0,2) or not (out/'report.json').is_file():
        raise RuntimeError(f'{name}: {proc.stderr[-1200:]}')
    return pack(out),read(work/'packets.json')


def run(folder, workers, reuse_folder):
    assert implementation()==LOCK['implementation_sha256']
    assert read(ROOT/'datasets/cohorts/current.json')=={k:LOCK[k] for k in ('cohort','cohort_sha256')}
    for field in ('cohort','source_profiles'):
        assert digest((ROOT/LOCK[field]).read_bytes())==LOCK[field+'_sha256']
    base=EX/LOCK['previous_full']
    assert digest((base/'artifacts.json').read_bytes())==LOCK['previous_full_artifacts_sha256']
    assert digest((base/'runs.json.gz').read_bytes())==read(base/'artifacts.json')['runs.json.gz']
    previous=read(base/'runs.json.gz')
    table={f'{job}--{i}':p for (job,i),p in profile_table().items()}
    assert set(table)==set(previous) and len(table)==LOCK['profiles']
    cache=folder/'cache'
    receipts(cache)
    questions=read(HERE/'requests.json') if (HERE/'requests.json').is_file() else {}
    for p in (HERE/'receipts').glob('*/*.json'):
        packet=read(p)
        body=questions[p.stem]
        assert packet['request']==body and digest(canonical(body))==p.parent.name
        assert packet['wire_sha256']==p.stem==digest(request_bytes('decider',body))
        dest=cache/p.parent.name/p.name
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,dest)
    frozen=original_panel()
    def one(name):
        filename=folder/'profiles'/(name+'.json.gz')
        stored=read(filename) if filename.exists() else None
        reused='resume'
        if stored and any((cache/digest(canonical(b))/(k+'.json')).exists() for k,b in stored['missing'].items()):
            stored=None
        if stored is None and reuse_folder and name in frozen and not any(
                q['choice'] is None for q in frozen[name]['semantic_requests']):
            src=reuse_folder/('normal-configuration' if name==LOCK['instance_profile'] else 'source/'+name)
            if (src/'report.json').is_file():
                data=pack(src)
                assert all(data[k]==v for k,v in frozen[name].items() if k!='evidence')
                if name==LOCK['instance_profile']:
                    assert read(src/'binding-evidence.json')==LOCK['instance_evidence']
                stored=dict(run=data,missing={},origin='343')
                reused='343'
        if stored is None:
            with TemporaryDirectory() as temp:
                data,missing=compile_profile(name,table[name],cache,Path(temp))
            stored=dict(run=data,missing=missing,origin='344')
            reused='scanned'
        run=stored['run']
        baseline.validate_profile(run,table[name],LOCK)
        assert run['compiled']==previous[name]['compiled'] and run['diagnostics']==previous[name]['diagnostics'],name
        assert bool(run['instance_state'])==(name==LOCK['instance_profile'])
        if run['instance_state']:
            assert run['instance_state']==frozen[name]['instance_state']
        assert set(stored['missing'])=={q['request_sha256'] for q in run['semantic_requests'] if q['choice'] is None}
        if reused!='resume':
            atomic(filename,gzip.compress(canonical(stored),mtime=0))
        return name,reused
    with ThreadPoolExecutor(workers) as pool:
        futures=[pool.submit(one,n) for n in table]
        for i,f in enumerate(as_completed(futures),1):
            name,action=f.result()
            print(i,len(table),action,name,flush=True)
            if i%5==0:
                write(HERE/'checkpoint.json',dict(stage='scanning',profiles_done=i,profiles_total=len(table)))
    packets={}
    for name in table:
        stored=read(folder/'profiles'/(name+'.json.gz'))
        for k,b in stored['missing'].items():
            # The compressed report sorts object keys. Reconstruct the exact
            # Scanner wire order, checked against the original request digest.
            if b['questions']==CONSUMPTION:
                b=dict(model=b['model'],state={key:b['state'][key] for key in ('write','use','delivery')},
                       questions=CONSUMPTION)
            assert digest(request_bytes('decider',b))==k and packets.setdefault(k,b)==b
    write(folder/'pending.json',packets)
    write(HERE/'checkpoint.json',dict(stage='receipts' if packets else 'scoring',profiles_done=len(table),pending=len(packets)))
    print('unique missing requests',len(packets),flush=True)


if __name__=='__main__':
    if sys.argv[1:2]==['_scan']:
        sys.exit(record_missing())
    parser=argparse.ArgumentParser()
    parser.add_argument('work',type=Path)
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--reuse-343',type=Path)
    args=parser.parse_args()
    run(args.work.resolve(),args.workers,args.reuse_343)
