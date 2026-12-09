"""Positive and negative controls for the typed graph, independent of any registered project."""
import json
import sys
from types import SimpleNamespace
from scanner.__main__ import main
from scanner.authorization import observers
from scanner.authorization.decider import CreditDecider
from scanner.authorization.semantic_front import CREDIT, DEBIT
from scanner.authorization.paths import PathGraphs
from scanner.authorization.rule import classify
from scanner.source import canonical, digest

source="""pragma solidity ^0.8.0;
interface Asset {function transferFrom(address,address,uint256) external returns(bool);}
interface Query {function read() external returns(uint256);}
contract Book {
    mapping(uint => mapping(address=>uint)) public book;
    mapping(address=>uint) public balanceOf;
    Asset immutable unit;
    constructor(Asset t){unit=t;}
    function one(address recipient,uint n) external {book[2][recipient]+=n;}
    function two(address recipient,uint n,uint m) external {book[1][msg.sender]-=m;book[2][recipient]+=n;}
    function checked(address a,uint n) external {require(unit.transferFrom(msg.sender,address(this),n));balanceOf[a]+=n;}
    function ignored(address a,uint n) external {unit.transferFrom(msg.sender,address(this),n);balanceOf[a]+=n;}
    function noteFalse(address a,uint n) external {if (!unit.transferFrom(msg.sender,address(this),n)) {balanceOf[a]+=n;}}
    function wrongCheck(address a,uint n) external {unit.transferFrom(msg.sender,address(this),n);require(unit.transferFrom(a,msg.sender,n));balanceOf[a]+=n;}
    function afterCheck(address a,uint n) external {bool ok=unit.transferFrom(msg.sender,address(this),n);balanceOf[a]+=n;require(ok == true);}
    function extraBranch(address a,uint n,bool skip) external {bool ok=unit.transferFrom(msg.sender,address(this),n);require(ok || skip);balanceOf[a]+=n;}
    function separateAsset(address a,uint n) external {book[1][msg.sender]-=n;book[2][a]+=n;}
    function separateAmount(address a,uint n,uint m) external {book[1][msg.sender]-=m;book[1][a]+=n;}
    function transferUnits(address a,uint n) external {balanceOf[msg.sender]-=n;balanceOf[a]+=n;}
    function anyData(address dst,bytes calldata payload) external returns(bool) { (bool v,)=dst.call(payload);return v; }
    function fixedData(address dst) external returns(bool) {(bool v,)=dst.call(abi.encodeWithSelector(bytes4(0x12345678)));return v;}
    function knownSelector(address dst) external returns(bool) {(bool ok,)=dst.call(abi.encodeWithSelector(Asset.transferFrom.selector, address(this), address(this), uint(1)));return ok;}
    function fixedMethod(address dst,uint n) external returns(bool) {(bool ok,)=dst.call(abi.encodeWithSignature("record(uint256)",n));return ok;}
    function chosenMethod(address dst,bytes4 sel,uint n) external returns(bool) {(bool ok,)=dst.call(abi.encodeWithSelector(sel,n));return ok;}
    function rawFixed(address dst) external returns(bool) {(bool v,)=dst.call(hex"12345678");return v;}
}
"""

def test_payment_commit_and_independent_decisions(tmp_path,monkeypatch):
    def answer(self, context, question):
        return dict(choice='yes' if question in (DEBIT,CREDIT) else 'no', status='fixture',
                    request_sha256=digest(canonical([context,question])))
    src, out = tmp_path/'Book.sol',tmp_path/'scan'
    src.write_text(source)
    monkeypatch.setattr(CreditDecider,'binary',answer)
    monkeypatch.setattr(sys,'argv',['scanner','scan',str(src),'--detectors','C1,C2,E1,E2,E3','--output',str(out)])
    assert main() in (0,2)
    rows = {e['entry']['signature'].split('(')[0]:e['decisions']
            for e in json.loads((out/'authorization-graphs.json').read_bytes())['entries']}
    def risks(name):
        return {d['kind']:d['risk'] for d in rows[name]}
    for name in ('two','separateAsset','separateAmount'):
        assert risks(name)=={'debit':[False],'ledger credit':[True]},name
    for name in ('checked','afterCheck','ignored','noteFalse','extraBranch','wrongCheck'):
        d, = [d for d in rows[name] if d['kind']=='ledger credit']
        assert d['risk']==[name not in ('checked','afterCheck')],name
        if name in ('ignored','noteFalse','wrongCheck'):
            assert 'principal for this credit' not in d['basis_sources']
    assert 'ledger credit' not in risks('transferUnits') and 'ledger destination' in risks('transferUnits')
    assert risks('fixedData')==risks('rawFixed')=={'dispatch target':[True]}
    assert risks('knownSelector').get('dispatch target')==[True] and 'instruction' not in risks('knownSelector')
    assert risks('fixedMethod')=={'dispatch target':[True]}
    assert risks('chosenMethod')==risks('anyData')
    instruction, = [d for d in rows['chosenMethod'] if d['kind']=='instruction']
    assert [x['name'] for x in instruction['influence']['inputs']]==['sel']
    assert risks('anyData')=={'dispatch target':[True],'instruction':[True]}


def test_bound_observer_exports_both_market_choices():
    class Caller:
        entry = dict(host='Book',host_file='T')
        state = {'9':dict(name='registry')}
        frames = {
            1:dict(n='getPair(address,address)',p=0),
            2:dict(n='use()',p=0),
            3:dict(n='observe(address,address,address)',p=0,args=[5,6,7],sender=4),
        }
        inputs = {f'parameter:{i}':(f'A{i-1}',name) for i,name in enumerate(('factory','left','right'),1)}
        values = {1:dict(k='entry_parameter',o=['parameter:1']),2:dict(o=['return:frame:1']),3:dict(d=9),
                  5:dict(k='entry_parameter',o=['parameter:2']),6:dict(k='entry_parameter',o=['parameter:3'])}
        own = [dict(k='external_call',f=i,target=i,args=[5,6] if i==1 else [],at=['T',i],i=i,c=[])
               for i in (1,2,3)]

        def val(self,ref):
            return {1:'A0',2:'market',3:'R9',4:'S',5:'A1',6:'A2',7:'A3',None:'S'}[ref]

        def actor(self,value):
            return value=='A0'

        def guards_for(self,effect):
            return ('bool',True)

    m = Caller()
    observer = SimpleNamespace(guards_for=m.guards_for,entry=dict(host='Observer',host_file='T'))
    matches = {m.frames[3]['n']:[(observer,dict(at=['O',1]),'R1','ledger.pair',1,0,1,2)]}
    inst = dict(hosts=[dict(contract='Book',source='T',instance='book')],
                reads=[dict(instance='book',member='registry',kind='storage',status='known',
                            target_code=dict(contract='Observer',source='T'))])
    rows = list(observers.joined(m,matches,inst))
    assert [kind for _,kind,_,_ in rows]==['executed market','registered market']
    for family,kind,e,g in rows:
        assert family=='C2' and g.influence['via']==[['T',1],['T',2],['T',3],['O',1]]
        paths=PathGraphs()
        paths.add(g,kind)
        assert paths.solve()[0]['feasible']
    assert not list(observers.joined(m,matches,{})) and m.link_issues


def test_signed_holder_is_equal_on_this_path():
    from scanner.authorization.graph import Graph
    model = SimpleNamespace(guards_for=lambda e:('bool',True))
    for condition, risk in ((('=','A2','A0'),False),(('distinct','A2','A0'),True),
                            (('or',('=','A2','A0'),('pred','skip')),True)):
        g = Graph(model,{'i':1},['ledger'],'A1')
        g.influence = dict(mode='operand')
        g.delegated('object','A1','signed',('bool',True),owner='A0',operator='U',recipient='A1',
                    issuer='A0',resource_holder='A2',key=('instruction',))
        g.path.append(g.predicate(condition))
        assert classify(g.export('ledger credit'))['risk']==[risk]
