from copy import deepcopy
import json
from pathlib import Path
import pytest
from src.analysis.solidity_ast_facts import Extractor, build_graph
from src.analysis.compact_graph import build_compact, restore_graph, canonical
from src.analysis.compact_graph_objects import pack_objects, unpack_objects

FIXTURE = Path(__file__).parent / 'fixtures/solidity_ast'


def extract():
    return Extractor((FIXTURE/'sample.sol').read_text(), json.loads((FIXTURE/'sample.ast.json').read_text()), 'sample.sol').extract()


def test_builtin_require_and_storage_writes_are_not_opaque_calls():
    f = extract()
    checks = [x for x in f['facts'] if x['subtype'] == 'require']
    assert len(checks) == 1 and checks[0]['condition']['text'] == 'who == s.owner'
    sets = [x for x in f['facts'] if x['kind'] == 'set']
    assert {x['operator'] for x in sets} == {'-=', 'push', 'pop'}
    assert all(x['writes'][0]['storage'] for x in sets)
    graph = build_graph(f)
    require_point = next(n for n in graph['nodes'] if n['id'] == checks[0]['point'])
    assert require_point['success_requires'] == 'who == s.owner'
    assert any(e['source'] == require_point['id'] and e.get('outcome') is False for e in graph['edges'])


def test_loops_continue_and_callsite_bindings_stay_scoped():
    f = extract()
    calls = [x for x in f['facts'] if x.get('callee_name') == 'debit']
    assert len(calls) == 2
    assert [x['bindings'][1]['actual']['text'] for x in calls] == ['who', 's.winner']
    graph = build_graph(f)
    edges = [e for e in graph['edges'] if e['type'] == 'argument_binding' and e['position'] == 1]
    assert len({e['context'] for e in edges}) == 2
    assert edges[0]['target'] == edges[1]['target']
    assert any(e.get('outcome') == 'backedge' for e in graph['edges'])
    assert any(e.get('outcome') == 'continue' and e['target'].endswith(':step') for e in graph['edges'])
    assert any(e.get('outcome') is False and e['target'].endswith(':after') for e in graph['edges'])


def test_complete_nested_encoding_and_derived_edge_evidence_roundtrip():
    graph = build_graph(extract())
    compact, mapping = build_compact(graph, 'test')
    packed = pack_objects(compact)
    assert packed['derived_edge_evidence']
    assert canonical(restore_graph(unpack_objects(packed),mapping)) == canonical(graph)
    broken = deepcopy(packed)
    table = next(t for t in broken['nodes'] if any(isinstance(v,list) and v and v[0]=='@object' for row in t['rows'] for v in row))
    row_value = next(v for row in table['rows'] for v in row if isinstance(v,list) and v and v[0]=='@object')
    row_value.append('extra')
    with pytest.raises(ValueError, match='schema width'):
        unpack_objects(broken)
