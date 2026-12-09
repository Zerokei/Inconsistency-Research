"""Exercise principal, fee, storage snapshots and delegated transfer bounds through the CLI."""
import json
from pathlib import Path
import subprocess
import sys


def test_funded_transfer(tmp_path):
    src=tmp_path/'Book.sol'
    src.write_text("""pragma solidity ^0.8.0;
contract Book {
    mapping(address=>uint) private balances;
    mapping(address=>mapping(address=>uint)) private grants;
    mapping(address=>uint) private bonusBalance;
    function balanceOf(address a) external view returns(uint) { return read(a); }
    function read(address a) internal view returns(uint) { return balances[a]; }
    function allowance(address a,address b) public view returns(uint) { return grants[a][b]; }
    function give(address b,uint x) internal { balances[b]+=x; }
    function split(address a,address b,address feeTo,uint x,uint fee) internal {
        balances[a]-=x; give(feeTo,fee); give(b,x-fee);
    }
    function self(address b,address f,uint x,uint fee) external { split(msg.sender,b,f,x,fee); }
    function delegated(address a,address b,address f,uint x,uint fee) external {
        grants[a][msg.sender]-=x; split(a,b,f,x,fee);
    }
    function otherSpender(address a,address b,address f,uint x,uint fee) external {
        grants[a][b]-=x; split(a,b,f,x,fee);
    }
    function duplicate(address b,address f,uint x) external {
        balances[msg.sender]-=x; give(b,x); give(f,x);
    }
    function duplicateFee(address b,address f,uint x,uint fee) external {
        balances[msg.sender]-=x; give(f,fee); give(f,fee); give(b,x-fee);
    }
    function separated(address b,uint x) external {
        balances[msg.sender]-=x; (bool ok,)=b.call(""); require(ok); give(b,x);
    }
    function otherAsset(address b,uint x) external { bonusBalance[msg.sender]-=x; give(b,x); }
    function unrelated(address b,address f,uint x,uint y) external {
        balances[msg.sender]-=x; give(b,x); give(f,y);
    }
    function optional(address b,uint x,bool charged) external { if(charged) balances[msg.sender]-=x; give(b,x); }
    function wrap(address b,uint x,uint fee) external {
        balances[msg.sender]-=x; unchecked { give(b,x-fee); }
    }
    function stale(address b,uint x) external {
        uint old=balances[msg.sender]; balances[msg.sender]=old+10; balances[msg.sender]=old-x; give(b,x);
    }
    function grantFirst(address a,address b,uint x) external {
        grants[a][msg.sender]=x; grants[a][msg.sender]-=x; balances[a]-=x; give(b,x);
    }
    function signedDelta(address a,uint x) external {
        uint old=balances[a]; require(old>=x); unchecked { balances[a]=old-x; }
        give(msg.sender,x);
    }
}
""")
    out=tmp_path/'out'
    subprocess.run([sys.executable,'-m','scanner','scan',str(src),'--detectors','E1,E2,E3',
                    '--static-only','--output',str(out)],cwd=Path(__file__).resolve().parents[1],check=True)
    rows=json.loads((out/'authorization-graphs.json').read_bytes())['entries']
    def decisions(name,kind):
        row,=[r for r in rows if r['entry']['signature'].split('(')[0]==name]
        assert not row['limitations']
        return [d for d in row['decisions'] if d['kind']==kind and d['feasible']]
    for name in ('self','delegated'):
        credits=decisions(name,'ledger credit')
        assert {d['transfer_evidence']['portion'] for d in credits}=={'net','deducted fee'}
        assert all(d['risk']==[False] for d in credits)
    for name in ('otherSpender','duplicate','otherAsset','optional','wrap','stale','grantFirst','separated'):
        credits=decisions(name,'ledger credit')
        assert credits and any(d['risk']==[True] for d in credits),name
    unrelated=decisions('unrelated','ledger credit')
    assert [(d['risk'],bool(d.get('transfer_evidence'))) for d in unrelated]==[([False],True),([True],False)]
    duplicate_fee=decisions('duplicateFee','ledger credit')
    assert [d['risk'] for d in duplicate_fee]==[[True],[True],[False]]
    assert any(d['risk']==[True] for d in decisions('signedDelta','debit'))
