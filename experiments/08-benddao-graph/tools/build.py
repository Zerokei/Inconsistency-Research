"""Separate stage 1 and 2: successful solc AST -> facts -> graph -> compact."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.analysis.solidity_ast_facts import Extractor, build_graph, dump
from src.analysis.compact_graph import build_compact, render_compact, validate_compact
from src.analysis.compact_graph_objects import pack_objects, render_objects, unpack_objects


def save(path, value, raw=False):
    text = value if raw else dump(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text() != text:
        raise ValueError(f'Frozen artifact differs: {path}')
    path.write_text(text)


def stage1():
    path = 'datasets/Code4rena/2024-07-benddao/source_code/IsolateLogic.sol'
    compiler = json.loads((EXP / 'inputs/compiler-output.json').read_text())
    assert not [e for e in compiler.get('errors', []) if e['severity'] == 'error']
    ast = compiler['sources']['source.sol']['ast']
    ex = Extractor((ROOT / path).read_text(), ast, path)
    assert all(not n.get('modifiers') for n in ex.unit_nodes.values())
    facts = ex.extract()
    save(EXP / 'inputs/facts.json', facts)
    print(dump(facts['coverage']))


def stage2():
    # This stage reads facts.json only. It cannot access compiler AST or reports.
    fp = EXP / 'inputs/facts.json'
    facts = json.loads(fp.read_text())
    graph = build_graph(facts)
    graph['facts_sha256'] = hashlib.sha256(fp.read_bytes()).hexdigest()
    graph_text = dump(graph)
    save(EXP / 'inputs/semantic-graph.json', graph_text, raw=True)
    compact, mapping = build_compact(graph, hashlib.sha256(graph_text.encode()).hexdigest())
    compact_text = render_compact(compact)
    validation = validate_compact(graph, compact, mapping)
    assert validation['all_passed'], validation
    mapping['compact_sha256'] = hashlib.sha256(compact_text.encode()).hexdigest()
    save(EXP / 'inputs/semantic-graph.compact.json', compact_text, raw=True)
    save(EXP / 'provenance/id-map.json', mapping)
    packed = pack_objects(compact)
    packed_text = render_objects(packed)
    assert unpack_objects(packed) == compact
    save(EXP / 'inputs/semantic-graph.model.json', packed_text, raw=True)
    validation['nested_object_roundtrip_equal'] = True
    validation['model_graph_sha256'] = hashlib.sha256(packed_text.encode()).hexdigest()
    validation['model_graph_characters'] = len(packed_text)
    validation['original_characters'] = len(graph_text)
    validation['compact_characters'] = len(compact_text)
    save(EXP / 'results/compact-validation.json', validation)
    print(dump({k:validation[k] for k in ['all_passed','retained','original_characters','compact_characters','model_graph_characters']}))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['facts', 'graph'])
    args = p.parse_args()
    stage1() if args.stage == 'facts' else stage2()
