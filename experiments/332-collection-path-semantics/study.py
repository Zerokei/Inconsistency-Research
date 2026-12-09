"""Rebuild pinned production scopes; solve the projected graph with the existing rule."""
import argparse
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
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
sys.path[:0] = [str(ROOT/'Scanner'), str(EX/'324-scanner-authorization-graph')]
from run_scope import materialize
from scanner.source import read_project
from scanner.authorization.decider import CreditDecider
from scanner.authorization.extract import Extractor
from scanner.authorization.graph import Graph
from scanner.authorization.rule import classify
from immutable import required_roles

JOBS = json.loads((HERE/'manifest.json').read_bytes())['profiles']

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def compile_group(files, settings, binary, objects=None):
    request = dict(files=files, settings=settings, compiler=str(binary), objects=objects)
    proc = subprocess.run(['node',str(HERE/'frontend.cjs')], input=json.dumps(request), text=True,
                          capture_output=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-3500:])
    return json.loads(proc.stdout)

def project(row, key, state, files, fixed_roles):
    ir = row[key]
    entry = row['entry']
    decider = CreditDecider(None, False, True)
    m = Extractor(ir, entry, state, {}, files, decider)
    # Effects in a transaction must survive the root frame. The anonymous exit
    # query is also retained for a legal batch that performs no protected action.
    path = Graph(m, {'c':[]}, [], 'S')
    def restrict(g):
        if key == 'slice':
            for i in row['array_args']:
                g.path.append(g.predicate(('=',f'length(A{i})','0')))
        return g.export()
    completion = restrict(path)
    completion['decisions'] = []
    records = []
    for family, kind, effect, graph in m.facts({'C1','C2','E1','E2','E3'}):
        data = restrict(graph)
        record = dict(site=effect['at'],kind=kind,effect=effect['i'],family=family,scope=graph.operands,
                      graph=data,**classify(data))
        # Keep the original graph for the immutable-evidence ablation.
        record['graph'] = deepcopy(data)
        proofs = list(required_roles(m,effect,fixed_roles))
        if proofs:
            for guard,role in proofs:
                graph.basis('chooser',role,'required immutable identity',('g',guard))
            with_role = graph.export()
            record['immutable'] = dict(guards=proofs, graph=with_role, **classify(with_role))
        records.append(record)
    checks = [dict(site=c['at'], formula=m.guards[i], frame=c['f']) for i,c in enumerate(ir['conds']) if c and
              c['k'] in ('assert','require')]
    return dict(completion=dict(graph=completion,**classify(completion)), decisions=records, guards=checks,
                semantic_sites=m.semantic_sites, unknown=ir['unknown'])

def evaluate(data, files):
    sources = {f['path']:f['text'].encode() for f in files}
    rows = []
    for row in data['rows']:
        item = {k:row[k] for k in ('entry','error','limit','array_args','trace') if k in row}
        if 'slice' in row:
            for key in ('ir','slice'):
                item[key] = project(row,key,data['state'],sources,set(data['fixedRoles']))
        rows.append(item)
    return rows

def run(job):
    with TemporaryDirectory() as temp:
        work = Path(temp)
        root,binary = materialize(job,work,work/'cache')
        _,files,settings,_ = read_project(root,work/'config.json')
        receipt = json.loads(gzip.decompress((EX/'313-role-graph-project-solve/runs'/job/'01-compile.json.gz').read_bytes()))
        groups = []
        for group in receipt['groups']:
            selected = [dict(f,role='production' if f['path'] in group['production'] else 'dependency')
                        for f in files if f['path'] in group['files']]
            data = compile_group(selected,settings,binary,group['objects'])
            groups.append(evaluate(data,selected))
        return dict(config=receipt['config_sha256'],compiler=receipt['compiler'],compiler_sha256=receipt['compiler_sha256'],
                    uncompiled=receipt['uncompiled'],sources={f['path']:f['sha256'] for f in files},groups=groups)

def controls(text):
    file = dict(unit='Input.sol',path='Input.sol',text=text,role='production',sha256=digest(text.encode()),
                target_scope={'dependency_only_sections':[]})
    data = compile_group([file],{},ROOT/'Scanner/node_modules/solc')
    return dict(compiler=data['compiler'],sha256=file['sha256'],rows=evaluate(data,[file]))

def pack(data):
    return gzip.compress(json.dumps(data,sort_keys=True,ensure_ascii=False).encode(),mtime=0)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('output',type=Path)
    args=ap.parse_args()
    with ThreadPoolExecutor(max_workers=3) as pool:
        results=dict(zip(JOBS,pool.map(run,JOBS),strict=True))
    args.output.write_bytes(pack(results))
