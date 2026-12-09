"""Compile locked project groups and analyze all eligible entries per concrete host."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import subprocess

HERE=Path(__file__).resolve().parent
EX=HERE.parent
ROOT=EX.parent
sys.path[:0]=[str(HERE),str(ROOT/'Scanner'),str(EX/'324-scanner-authorization-graph'),str(EX/'330-custody-asset-choice')]
from run_scope import materialize
from scanner.source import read_project
from scanner.authorization.extract import Extractor

def compile_group(files,settings,binary,objects=None):
    request=dict(files=files,settings=settings,compiler=str(binary),objects=objects)
    proc=subprocess.run(['node',str(HERE/'frontend.cjs')],input=json.dumps(request),
                        capture_output=True,text=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-3000:])
    return json.loads(proc.stdout)

def evaluate(data):
    from reserves import domains,pairs
    from lower import study_host
    by_host=defaultdict(list)
    errors=[]
    for row in data['rows']:
        ir=row.get('ir')
        reason=(row.get('error') if ir is None else 'IR bound' if ir['limits']['truncated']
                else 'no successful exit' if ir['frames'][1]['end'] is None else None)
        if reason:
            errors.append(dict(entry=row['entry'],reason=reason))
            continue
        m=Extractor(ir,row['entry'],data['state'],{}, {}, None)
        m.sites={f['i']:f for f in row['facts']}
        by_host[row['entry']['host_file'],row['entry']['host']].append(m)
    links,records,anchors=[],[],[]
    for models in by_host.values():
        partitions=[fact for m in models for fact in domains(m)]
        movements=[fact for m in models for fact in pairs(m)]
        a,l,r=study_host(partitions,movements)
        anchors.extend(a)
        links.extend(l)
        records.extend(r)
    return dict(entries=[r['entry'] for r in data['rows']],errors=errors,partitions=anchors,paired=links,decisions=records)

def run(job):
    with TemporaryDirectory() as t:
        w=Path(t)
        root,binary=materialize(job,w,w/'cache')
        _,files,settings,_=read_project(root,w/'config.json')
        receipt=json.loads(gzip.decompress((EX/'313-role-graph-project-solve/runs'/job/'01-compile.json.gz').read_bytes()))
        groups=[]
        for g in receipt['groups']:
            selected=[dict(f,role='production' if f['path'] in g['production'] else 'dependency')
                      for f in files if f['path'] in g['files']]
            groups.append(evaluate(compile_group(selected,settings,binary,g['objects'])))
        return dict(config=receipt['config_sha256'],compiler=receipt['compiler'],compiler_sha256=receipt['compiler_sha256'],
                    uncompiled=receipt['uncompiled'],sources={f['path']:f['sha256'] for f in files},groups=groups)

def pack(value):
    return gzip.compress(json.dumps(value,sort_keys=True).encode(),mtime=0)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    args=p.parse_args()
    jobs=json.loads((HERE/'manifest.json').read_bytes())['profiles']
    with ThreadPoolExecutor(max_workers=3) as pool:
        runs=dict(zip(jobs,pool.map(run,jobs),strict=True))
    args.out.write_bytes(pack(runs))
