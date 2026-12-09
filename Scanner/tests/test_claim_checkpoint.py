"""A checkpoint certificate is tied to the beneficiary, amount formula and executed order."""
import json
import sys
from scanner.__main__ import main
from scanner.authorization.decider import CreditDecider


def test_claim_offset_certificate(tmp_path, monkeypatch):
    src = tmp_path/'Pool.sol'
    src.write_text("""pragma solidity ^0.8.0;
contract Pool {
    struct Row {uint marker; uint posted; uint stake;}
    mapping(address=>Row) private rows;
    uint rate;
    function gross(address a) internal view returns(uint) { return rows[a].stake * rate / 1e36; }
    function record(address a,address b) internal {
        Row storage r = rows[a];
        rows[b].posted = rows[b].posted + gross(a) - r.marker;
    }
    function paired(address a) external { record(a,a); rows[a].marker = gross(a); }
    function wrongHolder(address a,address b) external { record(a,b); rows[a].marker = gross(a); }
    function skipped(address a,bool on) external { if(on) record(a,a); rows[a].marker = gross(a); }
    function reversed(address a) external { rows[a].marker = gross(a); record(a,a); }
    function wrongValue(address a,uint q) external { record(a,a); rows[a].marker = q; }
    function stale(address a) external {
        uint saved=gross(a); record(a,a); rows[a].stake+=1; rows[a].marker=saved;
    }
    function discarded(address a) external { record(a,a); rows[a].posted=0; rows[a].marker=gross(a); }
    mapping(address=>mapping(uint=>uint)) private credits;
    mapping(address=>mapping(uint=>uint)) private offsets;
    function byPool(address a,uint pool) external {
        credits[a][pool] += rate - offsets[a][pool];
        offsets[a][pool] = rate;
    }
    function wrongPool(address a,uint x,uint y) external {
        credits[a][y] += rate - offsets[a][x];
        offsets[a][x] = rate;
    }
    mapping(address=>uint) private mixed;
    function balance(address a) external view returns(uint) { return mixed[a]; }
    function ambiguous(address a) external {
        rows[a].posted += rate-mixed[a];
        mixed[a]=rate;
    }
    function interrupted(address a,Pool other) external { record(a,a); other.paired(a); rows[a].marker=gross(a); }
    function refreshSelf(Pool other) external {
        record(msg.sender,msg.sender); other.paired(msg.sender); rows[msg.sender].marker=gross(msg.sender);
    }
    function chosenOffset(uint next) external {
        record(msg.sender,msg.sender); rows[msg.sender].marker=next;
    }
    function otherBasis(address who) external {
        record(msg.sender,msg.sender); rows[msg.sender].marker=gross(who);
    }
    function savedBasis() external {
        uint old=gross(msg.sender); record(msg.sender,msg.sender);
        rows[msg.sender].stake+=1; rows[msg.sender].marker=old;
    }
}""")
    # Even a positive semantic answer cannot establish a missing data relation.
    monkeypatch.setattr(CreditDecider,'choose',lambda self,target:
                        dict(choice='yes',status='fixture',request_sha256='fixture'))
    out = tmp_path/'scan'
    monkeypatch.setattr(sys,'argv',['scanner','scan',str(src),'--detectors','C1,C2,E1,E2,E3',
                                   '--static-only','--output',str(out)])
    assert main()==0
    graph=json.loads((out/'authorization-graphs.json').read_bytes())
    certified={row['entry']['signature'] for row in graph['entries']
               if any(f.get('settlement',{}).get('rule')=='same-account claim offset'
                      for f in row['source_facts'])}
    assert certified=={'paired(address)','byPool(address,uint256)'}
    paired=next(r for r in graph['entries'] if r['entry']['signature']=='paired(address)')
    fact,=[f for f in paired['source_facts'] if f.get('settlement',{}).get('rule')]
    assert all(d['effect']!=fact['effect'] for d in paired['decisions'])
    assert any(d['site']==fact['settlement']['credit'] and d['kind']=='ledger credit' and d['risk']==[True]
               for d in paired['decisions'])
    for name in ('refreshSelf','chosenOffset','otherBasis','savedBasis'):
        entry=next(r for r in graph['entries'] if r['entry']['signature'].startswith(name+'('))
        reset=next(f for f in reversed(entry['source_facts']) if f.get('keys',[])[-1:]==[['field','marker']])
        assert ('offset_reset' in reset)==(name=='refreshSelf')
        assert 'settlement' not in reset
        assert any(d['kind']=='ledger credit' and d['effect']==reset['effect'] for d in entry['decisions'])==(name!='refreshSelf')
