import json
import sys

from scanner.__main__ import main
from scanner.authorization.decider import CreditDecider
from scanner.authorization.semantic_front import CREDIT, DEBIT, SourceIndex
from scanner.source import canonical, digest


def test_account_writes_require_an_affirmative_receipt(tmp_path, monkeypatch):
    source = tmp_path/'Mini.sol'
    source.write_text("""pragma solidity ^0.8.0;
contract Mini {
    mapping(address=>address) payoutBalance;
    mapping(address=>uint) x;
    mapping(address=>uint) claimBalance;
    function route(address a) external { payoutBalance[msg.sender]=a; }
    function post(address a) external { x[a]+=1; }
    function move(address a, address b, uint n) external { claimBalance[a]-=n; claimBalance[b]+=n; }
    function viewRoute(address u) external view returns(address) { return payoutBalance[u]; }
}""")
    def scan(name, detectors, expected_status=0):
        out = tmp_path/name
        monkeypatch.setattr(sys,'argv',['scanner','scan',str(source),'--detectors',detectors,
                        '--semantic-first','--static-only','--output',str(out)])
        assert main()==expected_status
        return {r['entry']['signature']:r for r in json.loads((out/'authorization-graphs.json').read_bytes())['entries']}

    recorded = []
    def answer(self, context, questions):
        recorded.append((questions,context))
        choice = 'yes' if questions == CREDIT and context['target'].startswith('x[') else 'no'
        return dict(status='fixture',choice=choice,request_sha256=digest(canonical([questions,context])))
    with monkeypatch.context() as patch:
        patch.setattr(CreditDecider,'binary',answer)
        full = scan('all','C1,C2,E1,E2,E3')
        single = scan('one','E3')
    assert {k:r['semantic_front'] for k,r in full.items()} == {k:r['semantic_front'] for k,r in single.items()}
    for question, state in recorded:
        assert question in (CREDIT, DEBIT) and set(state)=={'target','uses','declaration'}
    assert any('return payoutBalance[u]' in s['uses'] for _,s in recorded if 'payoutBalance[' in s['target'])
    route = single['route(address)']
    assert route['semantic_front'][0]['outcome']=='rejected' and not route['decisions']
    move = full['move(address,address,uint256)']
    assert {(p['axis'],p['outcome']) for p in move['semantic_front']} == {('debit','rejected'),('credit','rejected')}
    assert not move['decisions']
    post = single['post(address)']
    d, = post['decisions']
    assert d['kind']=='ledger credit' and d['risk']==[True]
    assert d['influence']['credit_semantics']['request']==post['semantic_front'][0]['proposal']['request_sha256']
    missing = scan('missing','E3',2)['route(address)']
    assert missing['semantic_front'][0]['outcome']=='incomplete'
    assert missing['limitations'] and not missing['decisions']

    with monkeypatch.context() as patch:
        patch.setattr(SourceIndex, 'write_context', lambda *args: None)
        no_context = scan('no-context','E3',2)['post(address)']
    assert no_context['semantic_front'][0]['outcome']=='incomplete'
    assert 'proposal' not in no_context['semantic_front'][0]
    assert no_context['limitations'] and not no_context['decisions']

    # A single accepted leg cannot establish an account-to-account transfer.
    with monkeypatch.context() as patch:
        patch.setattr(CreditDecider,'binary',lambda self,c,q: dict(
            status='fixture',choice='yes' if q==DEBIT else 'no',request_sha256='fixture'))
        partial = scan('debit-only','E1,E2,E3')['move(address,address,uint256)']
    assert [d['kind'] for d in partial['decisions']]==['debit']
    assert partial['decisions'][0]['influence']['debit_semantics']['request']=='fixture'


def test_admission_nomination_requires_an_independently_bound_local_resource(tmp_path, monkeypatch):
    path = tmp_path/'M.sol'
    path.write_text("""pragma solidity ^0.8.0;
interface T { function transfer(address,uint) external; function transferFrom(address,address,uint) external; }
contract M {
    address immutable who;
    T immutable asset;
    constructor(T t){ who=msg.sender; asset=t; }
    function send(address to,uint x) external { require(msg.sender==who); asset.transfer(to,x); }
    function relay(address from,address to,uint x) external { require(msg.sender==who); asset.transferFrom(from,to,x); }
}""")
    monkeypatch.setattr(CreditDecider,'binary',lambda self,c,q: dict(choice='no' if c.get('delegated_role_domain') else 'yes',status='fixture',request_sha256='fixture'))
    out = tmp_path/'out'
    monkeypatch.setattr(sys,'argv',['scanner','scan',str(path),'--detectors','E2','--semantic-first','--static-only','--output',str(out)])
    assert main()==0
    entries=json.loads((out/'authorization-graphs.json').read_bytes())['entries']
    local, = [d for r in entries if r['entry']['signature'].startswith('send(') for d in r['decisions'] if d['kind']=='destination']
    assert local['semantic_admissions'] and local['risk']==[False]
    foreign = [d for r in entries if r['entry']['signature'].startswith('relay(') for d in r['decisions']]
    assert foreign and all('semantic_admissions' not in d for d in foreign)
