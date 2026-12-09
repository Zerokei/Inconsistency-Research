"""Supply a linked Solidity AST to the frozen detector. Application rules stay in 258."""
from functools import lru_cache
import json
from pathlib import Path
import runpy
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
review = runpy.run_path(str(HERE.parent / '258-holder-forwarding-proof/review.py'))
base = review['base']
SingleUnit = base.Unit


class LinkedUnit(SingleUnit):
    def __init__(self, index, entry, sources, input_ids):
        request = json.dumps({'entry': entry, 'sources': sources}).encode()
        compiler = json.loads(subprocess.check_output(['node', str(HERE / 'compile.cjs')], input=request))
        output = compiler['sources']
        self.index = index
        self.tree = output[entry]['ast']
        self.compiler = compiler['compiler']
        self.missing = []
        self.mode = 'typed'
        self.raw = sources[entry].encode()
        self.nodes = {}
        self.parents = {}
        self.contracts = {}
        self.files = {}
        dependency_ids = dict(input_ids)
        for name in sorted(output.keys() - input_ids.keys()):
            dependency_ids[name] = len(dependency_ids)
        self.file_map = {dependency_ids[name]: name for name in output}
        for name, unit in output.items():
            self.files[unit['id']] = dependency_ids[name], sources[name].encode()
            ast = unit['ast']
            self.nodes.update({n['id']: n for n in base.walk(ast) if 'id' in n})
            for declaration in ast['nodes']:
                if declaration['nodeType'] != 'ContractDefinition':
                    continue
                self.parents.update({member['id']: declaration['name'] for member in declaration['nodes']})
                # Concrete imports resolve by compiler ID, but do not become
                # additional candidate hosts. Libraries are looked up by kind in 258.
                if name == entry or declaration['contractKind'] == 'library':
                    key = declaration['name']
                    if key in self.contracts:
                        raise ValueError(f'ambiguous declaration in linked unit: {key}')
                    self.contracts[key] = declaration

    def text(self, node):
        start, size, file_id = map(int, node['src'].split(':'))
        return self.files[file_id][1][start:start + size].decode()

    def loc(self, node):
        start, _, file_id = map(int, node['src'].split(':'))
        index, raw = self.files[file_id]
        return [index, 1 + raw.count(b'\n', 0, start)]

    def library_calls(self):
        """Record compiler-resolved root callsites separately from the verdict."""
        calls = []
        for contract in self.tree['nodes']:
            if contract['nodeType'] != 'ContractDefinition':
                continue
            for method in self.functions(contract):
                if not base.runtime(method):
                    continue
                for node in base.walk(method['body']):
                    if node['nodeType'] != 'FunctionCall':
                        continue
                    target = self.decl(node['expression'])
                    owner = self.parents.get(target.get('id'))
                    if target.get('body') and self.contracts.get(owner, {}).get('contractKind') == 'library':
                        calls.append({'caller': method['name'], 'site': self.loc(node),
                                      'method': owner + '.' + target['name'], 'definition': self.loc(target)})
        return calls


def analyze(packet):
    context = packet.pop('compiler_context')
    roots = context['roots']
    sources = dict(zip(roots, packet['units'], strict=True))
    if len(sources) != len(roots) or sources.keys() & context['dependencies'].keys():
        raise ValueError('source unit paths must be unique')
    sources.update(context['dependencies'])
    entry = context['entry']
    entry_index = roots.index(entry)
    linked = LinkedUnit(entry_index, entry, sources, {name: i for i, name in enumerate(roots)})

    @lru_cache(None)
    def compile_unit(source, index):
        if source != packet['units'][index]:
            raise ValueError('unexpected source bytes')
        return linked if index == entry_index else SingleUnit(source, index)

    with patch.object(base, 'Unit', compile_unit):
        result = review['analyze'](packet)
    result['compilation'] = {'root': entry_index, 'source_map': linked.file_map,
                             'library_calls': linked.library_calls()}
    return result


if __name__ == '__main__':
    print(json.dumps(analyze(json.load(sys.stdin))))
