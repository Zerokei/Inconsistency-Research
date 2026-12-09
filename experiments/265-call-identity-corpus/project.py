"""Retry incomplete frontends with hash-matched archived Solidity import closures."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import runpy
import subprocess
import sys
from unittest.mock import patch
from corpus import HERE, EXP, M, cases, dev, packet_for, primary, save

ARCH = EXP/'11-actaint-buggy-batch'
entries = dev['registered'](M['context_plan'])['entries']
fixed = {e['root_id']:e for e in dev['registered'](M['context_fix_plan'])['entries']
         if 'import-fix' in e['source_dir']}
entries = [fixed.get(e['root_id'],e) for e in entries]
by_hash = {}
for item in entries:
    by_hash.setdefault(item['entrypoint_sha256'],[]).append(item)
sys.path.insert(0,str(ARCH/'tools'))
tree_hash = runpy.run_path(str(ARCH/'tools/batch_runner_v2.py'))['tree_sha256']
linked = runpy.run_path(str(EXP/'261-wildcat-controller-closure/review_with_imports.py'))
base = linked['base']
single = linked['SingleUnit']


def context(source, rootname):
    h = dev['digest'](source.encode())
    choices = by_hash.get(h,[])
    supplement = M['context_supplements'].get(h)
    if supplement:
        choices = [e for e in entries if e['root_id']==supplement['root']]
    if len({c['source_tree_sha256'] for c in choices})>1:
        raise ValueError('ambiguous archived source closure')
    if not choices:
        return dict(entry=rootname,sources={rootname:source},remappings=[],version=None),None
    c = choices[0]
    directory = ARCH/c['source_dir']
    assert tree_hash(directory) == c['source_tree_sha256']
    inputs = {p.relative_to(directory).as_posix():p.read_bytes().decode()
              for p in sorted(directory.rglob('*.sol'))}
    entry = supplement['entry'] if supplement else c['entrypoint']
    if entry in inputs:
        assert inputs[entry] == source
    else:
        assert supplement
        inputs[entry] = source
    return dict(entry=entry,sources=inputs,remappings=c['remappings'],version=c['compiler_version']),c['root_id']


class Unit(linked['LinkedUnit']):
    def __init__(self, index, spec, output, ids, docs):
        entry = spec['entry']
        self.raw = spec['sources'][entry].encode()
        self.index, self.mode, self.missing, self.compiler = index,'typed',[],output['compiler']
        self.tree = output['sources'][entry]['ast']
        self.nodes, self.parents, self.contracts, self.files = {}, {}, {}, {}
        for name, module in output['sources'].items():
            text = spec['sources'][str(Path(name))]
            doc = ids.setdefault(dev['digest'](text.encode()),len(ids))
            docs[doc] = text
            self.files[module['id']] = doc, text.encode()
            ast = module['ast']
            self.nodes.update({n['id']:n for n in base.walk(ast) if 'id' in n})
            for c in ast['nodes']:
                if c['nodeType']!='ContractDefinition':
                    continue
                self.parents.update({n['id']:c['name'] for n in c['nodes']})
                if name == entry or c['contractKind']=='library':
                    if c['name'] in self.contracts:
                        raise ValueError('ambiguous linked contract '+c['name'])
                    self.contracts[c['name']] = c


class Unavailable:
    def __init__(self,index,why):
        self.index,self.mode,self.compiler,self.missing=index,'unavailable',None,[why]
        self.contracts={}


def run_case(case):
    packet,scopes = packet_for(case)
    first = dev['read'](HERE/'unassisted'/f'{case}.json')
    root_hash = dev['digest'](json.dumps(packet).encode())
    if 'error' not in first and all(u['mode']=='typed' for u in first['units']):
        return {'from':'unassisted','root_packet_sha256':root_hash}
    units, contexts = [], []
    docs = dict(enumerate(packet['units']))
    ids = {dev['digest'](s.encode()):i for i,s in docs.items()}
    paths = {h:p for p,h in M['sources'][case]['sources'].items()}
    for i,source in enumerate(packet['units']):
        h = dev['digest'](source.encode())
        if not first.get('error') and first.get('packet_sha256')==root_hash and first['units'][i]['mode']=='typed':
            units.append(single(source,i))
            continue
        spec, provenance = context(source,Path(paths[h]).name)
        proc = subprocess.run(['node',str(HERE/'compile.cjs')],input=json.dumps(spec),
                              text=True,capture_output=True,timeout=90)
        out = json.loads(proc.stdout) if not proc.returncode else {'error':proc.stderr[-350:]}
        contexts.append({'unit':i,'root':provenance,'error':out.get('error')})
        if out.get('error'):
            try:
                unit = single(source,i)
            except (ValueError,subprocess.SubprocessError):
                unit = Unavailable(i,out['error'])
        else:
            unit = Unit(i,spec,out,ids,docs)
        units.append(unit)
    def get_unit(source,i):
        assert packet['units'][i] == source
        return units[i]
    with patch.object(base,'Unit',get_unit):
        result = linked['review']['analyze'](packet)
    records = result['records']
    result['records'] = [r for r in records if primary(r,scopes)]
    result['scope_filtered'] = [(r['target'],r['entry']) for r in records if not primary(r,scopes)]
    result.update(root_packet_sha256=root_hash,contexts=contexts,
                  documents={i:dev['digest'](s.encode()) for i,s in docs.items()})
    if result['records']:
        save(HERE/'extra-docs'/f'{case}.json',{i:s for i,s in docs.items() if i>=len(packet['units'])})
    return result


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--one')
    cli.add_argument('--workers',type=int,default=3)
    args=cli.parse_args()
    if args.one:
        save(HERE/'static'/f'{args.one}.json',run_case(args.one))
    else:
        def call(case):
            path=HERE/'static'/f'{case}.json'
            if path.exists() and 'error' not in dev['read'](path):
                return
            p=subprocess.run([sys.executable,__file__,'--one',case],capture_output=True,text=True,timeout=360)
            if p.returncode:
                save(path,dict(error='analysis_error',detail=p.stderr[-2200:]))
                print(case,'error',flush=True)
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(call,cases))
