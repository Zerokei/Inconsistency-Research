"""Rebuild registered project scopes and apply the same projection to every entry."""
import argparse
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
sys.path[:0] = [str(ROOT/'Scanner'),str(EX/'324-scanner-authorization-graph')]
from run_scope import materialize
from scanner.source import read_project
from scanner.authorization.extract import Extractor
from scanner.authorization.rule import classify
from lower import decisions

JOBS = ('deployment-800b5db271e518a2','deployment-f544d0a6eb18055f','formal-c4-decent',
        'deployment-d3f2675274e39e96','formal-c4-vader-2021-11','formal-c4-behodler','formal-c4-jpegd')

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def compiler(files, settings, binary, normalize=True):
    proc = subprocess.run(['node',str(HERE/'frontend.cjs')], text=True, capture_output=True,
        input=json.dumps(dict(files=files,settings=settings,compiler=str(binary),normalize=normalize)))
    if proc.returncode:
        raise RuntimeError(proc.stderr[-3000:])
    return json.loads(proc.stdout)

def evaluate(data):
    entries = []
    for row in data['rows']:
        entry = row['entry']
        if not row.get('ir'):
            entries.append(dict(entry=entry, error=row['error'], decisions=[]))
            continue
        m = Extractor(row['ir'],entry,data['state'],{}, {}, None)
        records = []
        for effect, g in decisions(m):
            graph = deepcopy(g.export())
            onward = []
            for call in m.own:
                if (call['i'] <= effect['i'] or call['k']!='external_call' or
                    m.val(call.get('target')) != g.operands['scope'][1] or
                    g.operands['object'] not in (m.val(i) for i in call.get('args',[]))):
                    continue
                extra = g.predicate(m.guards_for(call))
                joint = deepcopy(g.export())
                joint['path'] = [*joint['path'],extra]
                if classify(joint)['feasible']:
                    onward.append(dict(site=call['at'],method=call['method'],graph=joint))
            # Independent sensitivity check: could two successful calls at the
            # same entry state choose different assets? Report this separately.
            choice = None
            if g.operands['object'] in {role for role,_ in m.inputs.values()}:
                g.choice_may_vary(effect,[g.operands['object']])
                probe = deepcopy(g.export())
                choice = dict(graph=probe,feasible=classify(probe)['feasible'])
            records.append(dict(variation=choice,site=effect['at'],effect=effect['i'],operands=g.operands, bases=g.provenance,
                                graph=graph, onward=onward, **classify(graph)))
        entries.append(dict(entry=entry,decisions=records))
    return entries

def run(job, normalize=True):
    with TemporaryDirectory() as temp:
        work = Path(temp)
        root,binary = materialize(job,work,work/'cache')
        _,files,settings,_ = read_project(root,work/'config.json')
        receipt = json.loads(gzip.decompress((EX/'313-role-graph-project-solve/runs'/job/'01-compile.json.gz').read_bytes()))
        entries, normalizations = [], []
        for group in receipt['groups']:
            sources = [dict(f,role='production' if f['path'] in group['production'] else 'dependency')
                       for f in files if f['path'] in group['files']]
            data = compiler(sources,settings,binary,normalize)
            entries.extend(evaluate(data))
            normalizations.extend(data['evidence'])
        return dict(config=receipt['config_sha256'], compiler=receipt['compiler'], compiler_sha256=receipt['compiler_sha256'],
                    build_groups=len(receipt['groups']), uncompiled=receipt['uncompiled'],
                    sources={f['path']:f['sha256'] for f in files},entries=entries,normalizations=normalizations)

if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    args=p.parse_args()
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=3) as pool:
        runs=dict(zip(JOBS,pool.map(run,JOBS),strict=True))
    ablation = {job:run(job,False) for job in JOBS[:2]}
    runs = {'project_runs':runs,'original_frontend':ablation}
    args.out.write_bytes(gzip.compress(json.dumps(runs,sort_keys=True).encode(),mtime=0))
