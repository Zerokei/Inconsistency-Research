import json
import re
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.fixture(scope='module',params=['ordinary names','opaque names'])
def entries(tmp_path_factory,request):
    work = tmp_path_factory.mktemp('account-uses')
    source = work/'Book.sol'
    source.write_text("""pragma solidity ^0.8.0;
interface T { function transfer(address dst,uint n) external returns(bool); }
contract Book {
    T asset;
    struct Cell { uint x; uint y; uint z; }
    mapping(address=>Cell) b;
    mapping(address=>mapping(uint=>uint)) t;
    function settleClass(uint n) external { t[msg.sender][1] -= n; require(asset.transfer(msg.sender,n)); }
    function classOne(address a,uint n) external { t[a][1] -= n; }
    function classTwo(address a,uint n) external { t[a][2] -= n; }
    function settle(uint n) external {
        require(b[msg.sender].y <= block.timestamp);
        b[msg.sender].x -= n;
        require(asset.transfer(msg.sender,n));
    }
    function take(address a,uint n) external { b[a].x -= n; }
    function own(uint n) external { b[msg.sender].x -= n; }
    function checked(address a,uint n) external { require(a==msg.sender); b[a].x -= n; }
    function count(address a,uint n) external { b[a].z -= n; }
    function stamp(address a) external { b[a].z = block.timestamp; }
    function put(address a,uint t) external { b[a].y = t; }
    function putOwn(uint t) external { b[msg.sender].y = t; }
    function nowFor(address a) external { b[a].y = block.timestamp; }
    function yesterday(address a) external { b[a].y = block.timestamp - 1; }
    function clear(address a) external { b[a].y = 0; }
    function countFixed(address a) external {
        b[a].z -= 1;
        require(asset.transfer(a,1));
    }
    function settleElsewhere(address a,uint n) external {
        if (a==msg.sender) { b[a].z -= n; }
        else { require(asset.transfer(a,n)); }
    }
}""")
    if request.param == 'ordinary names':
        names = dict(x='shares',y='unlockTime',z='history',Book='AccountBook')
        source.write_text(re.sub(r'\b(?:x|y|z|Book)\b',lambda m:names[m[0]],source.read_text()))
    out = work/'out'
    subprocess.run([sys.executable,'-m','scanner','scan',str(source),'--detectors','E1',
                    '--static-only','--output',str(out)],cwd=Path(__file__).resolve().parents[1],check=True)
    rows=json.loads((out/'authorization-graphs.json').read_bytes())['entries']
    assert all(not r['limitations'] for r in rows)
    return {r['entry']['signature'].split('(')[0]:r['decisions'] for r in rows}


def test_opaque_field_and_owner(entries):
    for name,risk in [('take',True),('own',False),('checked',False),('settle',False)]:
        d, = [d for d in entries[name] if d['kind']=='debit']
        assert d['field_evidence']['entry']=='settle(uint256)'
        assert d['feasible'] and d['risk']==[risk]


def test_auxiliary_field_and_incompatible_paths(entries):
    for name in ('count','stamp','countFixed','settleElsewhere','classTwo'):
        assert not entries[name]


def test_constant_qualifier(entries):
    d, = entries['classOne']
    assert d['risk']==[True] and d['field_evidence']['entry']=='settleClass(uint256)'


def test_actual_exercise_gate(entries):
    for name,risk in [('put',True),('putOwn',False),('nowFor',False),('yesterday',False),('clear',False)]:
        d, = [d for d in entries[name] if d['kind']=='exercise condition']
        assert d['field_evidence']['clock']=='block.timestamp'
        assert d['risk']==[risk]


def test_ambiguous_conversion_uses_only_local_semantics(tmp_path):
    from scanner.authorization.decider import CONSUMPTION, CreditDecider
    from unittest.mock import patch
    context = dict(write='table[u].x -= v;',use='require(v <= table[u].x);',delivery='asset.transfer(u,q);')
    for answer in ('yes','no',None):
        decider = CreditDecider(tmp_path,False,False)
        from scanner.review import DEC_VERSION
        receipt = dict(model=DEC_VERSION,answers={'consumption':dict(type='choice',choice=answer,
                       probabilities={key:float(key==answer) for key in ('yes','no')})}) if answer else None
        with patch('scanner.authorization.decider.ask',return_value=(receipt,{'source':'test'})) as ask:
            assert decider.consumption(context)['choice']==answer
            assert decider.consumption(context)['choice']==answer
            assert ask.call_count==1
            body=ask.call_args.args[1]
            assert body['state']==context and body['questions']==CONSUMPTION
