import json
from pathlib import Path
import subprocess
import sys

from scanner.authorization.decider import CreditDecider
from scanner.authorization.rule import classify


def test_default_scan_preserves_effect_scope_and_source_map(tmp_path):
    source = tmp_path/"Book.sol"
    source.write_text("""pragma solidity ^0.8.0;
contract Book {
    mapping(address => uint256) public balanceOf;
    function own(uint256 n) external { balanceOf[msg.sender] -= n; }
    function delegated(address account, uint256 n) external { balanceOf[account] -= n; }
}
""")
    output = tmp_path/"report"
    subprocess.run([sys.executable,"-m","scanner","scan",str(source),"--detectors","E1",
                    "--static-only","--output",str(output)],cwd=Path(__file__).resolve().parents[1],check=True)
    sidecar=json.loads((output/"authorization-graphs.json").read_bytes())
    decisions={e["entry"]["signature"].split("(")[0]:e for e in sidecar["entries"] if e["decisions"]}
    for name,risk in (("own",False),("delegated",True)):
        row=decisions[name]
        d,=row["decisions"]
        graph=row["graphs"][d["graph"]]["graph"]
        assert d["site"][:2]==["Book.sol",4 if name=="own" else 5]
        assert set(graph)=={"schema","terms","path","nodes","edges"}
        assert classify(graph)=={"feasible":True,"risk":[risk]}
    stage=json.loads((output/"report.json").read_bytes())["detectors"]["E1"]
    assert stage["risk_decisions"]==1 and stage["decisions"]==2


def test_credit_semantics_missing_and_invalid_are_distinct(monkeypatch,tmp_path):
    missing=CreditDecider(tmp_path,False,False).choose("user.position += delta;")
    assert missing["choice"] is None and missing["status"]=="missing_receipt"
    monkeypatch.setattr("scanner.authorization.decider.ask",lambda *args: ({"answers":{}},{"source":"cache"}))
    bad=CreditDecider(tmp_path,False,False).choose("user.position += delta;")
    assert bad["choice"] is None and bad["status"]=="invalid_receipt"



class Model:
    frames = [None, {'at': 1}]

    def guards_for(self, effect):
        return ('bool', True)

    def val(self, ref):
        return 'S'


def choice(kind='ledger credit', obj='A1', effect_id=2, model=None):
    from scanner.authorization.graph import Graph
    g = Graph(model or Model(), {'f':1,'i':effect_id,'at':['Unit.sol',1]}, ['ledger'], obj)
    g.influence = dict(mode='operand', field=kind, value=obj)
    return g


def test_same_operation_independent_slots_and_evidence():
    from scanner.authorization.paths import PathGraphs
    model = Model()
    target = choice(model=model)
    caller = choice('debit','A0',model=model)
    # A signer fixes the recipient. The source-account decision has no such witness.
    target.delegated('object','A1','signed recipient',('bool',True),owner='A0',operator='U',
                     recipient='A1',issuer='A0',resource_holder='A0',key=('domain','message'))
    paths = PathGraphs()
    paths.add(caller,'debit')
    paths.add(target,'ledger credit')
    row, = paths.solve()
    assert row['risk']==[True,False]
    graph = row['graph']
    d1,d2 = [graph['edges'][i] for i in row['decisions']]
    assert d1['dst']==d2['dst'] and d1['field']!=d2['field']
    b, = [e for e in graph['edges'] if e['kind']=='ALLOWS']
    issuer, = [graph['edges'][i] for i in b['support'] if graph['edges'][i]['kind']=='ISSUES']
    issuer['src'] = d1['src']  # Another address signed the same terms.
    assert classify(graph)['risk']==[True,True]


def test_payment_requires_its_consideration_link_and_guard():
    g = choice()
    p = g.native_payment()
    g.funded([p], 'principal', ('pred','paid'))
    graph = g.export('ledger credit')
    assert classify(graph)['risk']==[True]  # the unpaid branch is feasible
    g.path.append(g.predicate(('pred','paid')))
    graph = g.export('ledger credit')
    assert classify(graph)['risk']==[False]
    link, = [e for e in graph['edges'] if e.get('relation')=='consideration']
    link['dst'] = p[0]  # A different response, despite the same payer and asset.
    assert classify(graph)['risk']==[True]


def test_independent_alternatives_and_wrong_resource():
    g = choice()
    ok = ('pred','registered')
    g.designated('chooser','U','first',ok)
    g.designated('chooser','U','second',('not',ok))
    graph = g.export('ledger credit')
    assert classify(graph)['risk']==[False]
    other = g.object_node('resource','other ledger')
    for e in graph['edges']:
        if e['kind']=='BIND' and graph['nodes'][e['src']]['kind']=='grant':
            e['dst']=other
    assert classify(graph)['risk']==[True]


def test_signed_spender_does_not_fix_recipient():
    g = choice()
    g.delegated('object','A1','signed spender',('bool',True),owner='A0',operator='A1',
                issuer='A0',resource_holder='A0',key=('domain','message'))
    assert classify(g.export('ledger credit'))['risk']==[True]
    approval = g.export('allowance update')
    assert classify(approval)['risk']==[False]
    holder, = [f for f in approval['edges'] if f['kind']=='HOLDS']
    holder['src'] = g.address('someone else')
    assert classify(approval)['risk']==[True]


def test_reject_legacy_graph_invalid_edges_and_circular_proof():
    import pytest
    with pytest.raises(ValueError):
        classify(dict(terms=[],path=[],decisions=[],bases=[]))
    g = choice()
    g.held('object','A1','holder')
    graph = g.export('ledger credit')
    b = graph['edges'][-1]
    b['support']=[len(graph['edges'])-1]
    with pytest.raises(ValueError):
        classify(graph)
    graph['edges'][0]['kind']='ALIAS'
    with pytest.raises(ValueError):
        classify(graph)


def test_claim_flow_covers_only_a_member_of_its_ledger():
    g = choice()
    operation = g.operation
    cell = g.resource()
    ledger = g.object_node('resource','balance ledger')
    other = g.object_node('resource','unrelated ledger')
    flow = g.flow('U','A1',ledger,operation,'claim')
    source = g.edge('PARTY',operation,g.address('U'),role='source',when=[])
    member = g.edge('BIND',cell,ledger,relation='part',when=[])
    g.permit_choice('chooser','U','ledger source',('bool',True),[flow,source,member])
    graph = g.export('ledger credit')
    assert classify(graph)['risk']==[False]
    graph['edges'][flow]['resource']=other
    assert classify(graph)['risk']==[True]


def test_principal_paid_to_another_recipient_does_not_cover_credit():
    g = choice()
    g.funded([g.native_payment()], 'principal', ('bool',True))
    graph = g.export('ledger credit')
    flow, = [e for e in graph['edges'] if e['kind']=='FLOW']
    flow['dst'] = g.address('fee collector')
    assert classify(graph)['risk']==[True]
