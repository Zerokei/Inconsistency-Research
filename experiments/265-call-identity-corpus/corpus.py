"""Run the frozen identity-reachability rules on each registered case in isolation."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import NamedTemporaryFile

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
ROOT = EXP.parent
DEV = EXP / '263-call-identity-taint'
dev = runpy.run_path(str(DEV/'run.py'))
M = dev['read'](HERE/'manifest.json')
for path, expected in M['frozen_files'].items():
    assert sha256((ROOT/path).read_bytes()).hexdigest() == expected
raw = gzip.decompress((ROOT/M['registry_snapshot']).read_bytes())
assert sha256(raw).hexdigest() == M['registry_sha256']
cases = {c['case_id']:c for c in json.loads(raw)['cases'] if c['status']=='classified'}
assert cases.keys() == M['sources'].keys()
scope_check = runpy.run_path(str(ROOT/'misc/dataset-workbench/source_target_scope.py'))['require_scope_coverage']
legacy = dev['read'](DEV/'manifest.json')


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=path.parent,delete=False) as stream:
        stream.write((json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode())
    Path(stream.name).replace(path)


def packet_for(case):
    record = cases[case]
    roots, scopes = {}, {}
    for source in record['source_files']:
        path = Path(source['path'])
        assert path.is_relative_to(Path(record['directory'])/'buggy') and path.suffix=='.sol'
        content = (ROOT/path).read_bytes()
        h = sha256(content).hexdigest()
        assert h == source['sha256'] == M['sources'][case]['sources'][str(path)]
        if str(path) in M['evaluation_only_files']:
            assert h == M['evaluation_only_files'][str(path)]
            continue
        scope = scope_check(content,source.get('target_scope'))
        if h in scopes and scopes[h] != scope:
            raise ValueError('conflicting roles for identical source')
        scopes[h] = scope
        roots[h] = content.decode()
    instances, edges = {}, []
    binding = M['sources'][case]['binding']
    if binding:
        path, h = binding
        assert any(a['path']==path and a['sha256']==h for a in record['assets'])
        graph = dev['registered']({'path':path,'sha256':h})
        assert graph['schema_version']==1
        aliases = {k:f'I{i}' for i,k in enumerate(graph['instances'])}
        for k,node in graph['instances'].items():
            if 'source_unit' in node:
                assert str(Path(record['directory'])/node['source_unit']) in M['sources'][case]['sources']
            instances[aliases[k]] = node.get('contract','@account')
        for edge in graph['bindings']:
            field = edge['field']
            assert str(Path(record['directory'])/field['source_unit']) in M['sources'][case]['sources']
            edges.append([aliases[edge['from_instance']],field['declaring_contract'],field['name'],
                          aliases[edge['to_instance']]])
    return dict(units=list(roots.values()),instances=instances,edges=edges), list(scopes.values())


def primary(row, scopes):
    unit, line = row['call'] if 'operation' in row else row['entry']
    contract = row.get('operation',row['target']).split('.')[0]
    return not any(contract in section['contracts'] or section['start_line'] <= line <= section['end_line']
                   for section in (scopes[unit] or {}).get('dependency_only_sections',[]))


def static(case):
    packet, scopes = packet_for(case)
    key = dev['digest'](json.dumps(packet).encode())
    if case in legacy['static']:
        descriptor = legacy['static'][case]
        result = dev['registered'](descriptor)[descriptor['key']]
        dev['documents'](case,packet,result,legacy)  # Includes the exact linked-input hash check.
    else:
        proc = subprocess.run([sys.executable,'-I',str(HERE/'worker.py')], input=json.dumps(packet),
                              text=True,capture_output=True,timeout=300)
        if proc.returncode:
            raise RuntimeError(proc.stderr[-3500:])
        result = {'packet_sha256':key, **json.loads(proc.stdout)}
    skipped = [r for r in result['records'] if not primary(r,scopes)]
    return {**result,'records':[r for r in result['records'] if primary(r,scopes)],
            'scope_filtered':[{'target':r['target'],'entry':r['entry']} for r in skipped]}


def one(case):
    path = HERE/'unassisted'/f'{case}.json'
    if path.is_file():
        cached = dev['read'](path)
        if 'error' not in cached and (case in legacy['static'] or
                cached['packet_sha256']==dev['digest'](json.dumps(packet_for(case)[0]).encode())):
            return
    try:
        result = static(case)
    except (ValueError, RuntimeError, subprocess.SubprocessError, OSError) as exc:
        result = {'error':type(exc).__name__,'detail':str(exc)}
    save(path,result)
    print(case, result.get('error','ok'), len(result.get('records',[])), flush=True)


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--workers',type=int,default=3)
    cli.add_argument('--case',action='append')
    args = cli.parse_args()
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(one,args.case or cases))
