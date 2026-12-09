"""Exercise the bindings of one public settlement through the normal compiler and solver."""
import json
import sys

from scanner.__main__ import main
from scanner.authorization import decider


def test_settlement_accounts_rate_and_skipped_accrual(monkeypatch,tmp_path):
    source = tmp_path/'Entry.sol'
    source.write_text("""pragma solidity ^0.8.0;
interface Token { function transfer(address,uint) external returns (bool); }
contract Entry {
    Token immutable token;
    constructor(Token t) { token=t; }
    uint index;
    mapping(address=>uint) aa;
    mapping(address=>uint) bb;
    mapping(address=>uint) cc;
    function withdraw(uint q,address to) external {
        require(aa[msg.sender]>=q);
        aa[msg.sender]-=q;
        token.transfer(to,q);
    }
    function settle(address holder,address recipient) internal {
        cc[recipient] += aa[holder]*(index-bb[holder]);
        bb[holder] = index;
    }
    function paired(address u) external { settle(u,u); }
    function aliasForm(address u) external {
        uint units=aa[u]; uint old=bb[u];
        cc[u] += (index-old)*units;
        bb[u]=index;
    }
    function arrayEntry(address u, uint[] calldata unused) external { settle(u,u); }
    function different(address u,address v) external { settle(u,v); }
    function chooseRate(address u,uint next) external { index=next; settle(u,u); }
    function tick(address u) external { index+=1; settle(u,u); }
    function skip(address u,bool credit) external {
        if (credit) { settle(u,u); } else { bb[u]=index; }
    }
}""")
    # Hold just the economic interpretation fixed; owner, index, guards and
    # payment are inferred from the compiled fixture for every entry.
    def answer(self,statement):
        return dict(choice='yes' if '+=' in statement else 'no',status='fixture',request_sha256='fixture')
    monkeypatch.setattr(decider.CreditDecider,'choose',answer)
    output=tmp_path/'output'
    monkeypatch.setattr(sys,'argv',['scanner','scan',str(source),'--detectors','C1,C2,E1,E2,E3',
                                    '--static-only','--output',str(output)])
    assert main()==0
    entries=json.loads((output/'authorization-graphs.json').read_bytes())['entries']
    rows={r['entry']['signature'].split('(')[0]:r for r in entries}
    def decisions(name,kind):
        return [d for d in rows[name]['decisions'] if d['kind']==kind]
    for name,risk in [('paired',False),('aliasForm',False),('different',True),('chooseRate',True),('tick',True)]:
        d,=decisions(name,'ledger credit')
        assert d['risk']==[risk]
        facts=[e['settlement'] for e in rows[name]['source_facts'] if 'settlement' in e]
        a,=[f for f in facts if f['role']=='accrual']
        assert bool(a.get('position_use'))== (not risk)
        assert a['same_holder']==(name!='different')
    assert any(d['risk']==[True] for d in decisions('skip','unsettled account entitlement'))
    array = rows['arrayEntry']
    sliced, = array['source_variants']
    assert [o['settlement']['role'] for o in sliced['facts'] if 'settlement' in o]==['accrual','checkpoint']
    assert all(d['risk']==[False] for d in decisions('arrayEntry','ledger credit'))


    # Disabling the semantic answer can change graph eligibility, never source facts.
    monkeypatch.setattr(decider.CreditDecider,'choose',lambda self,stmt:
                        dict(choice=None,status='static_only',request_sha256='fixture'))
    neutral=tmp_path/'neutral'
    monkeypatch.setattr(sys,'argv',['scanner','scan',str(source),'--detectors','C1',
                                    '--static-only','--output',str(neutral)])
    assert main()==0
    other=json.loads((neutral/'authorization-graphs.json').read_bytes())['entries']
    def facts(items):
        return [(r['entry'],r['source_context'],r['source_facts']) for r in items]
    assert facts(entries)==facts(other)
