"""Exercise role, asset and path binding from compiled sources through the normal CLI."""
import json
from pathlib import Path
import subprocess
import sys


def test_claim_funded_payout(tmp_path):
    # All external asset behavior is abstract. Only source classification is tested.
    src = tmp_path/'Book.sol'
    src.write_text("""pragma solidity ^0.8.0;
interface Unit {
    function transferFrom(address,address,uint256) external returns(bool);
    function transfer(address,uint256) external returns(bool);
}
contract Book {
    Unit internal immutable base;
    Unit internal immutable other;
    mapping(address=>uint256) internal units;
    constructor(Unit a, Unit b) { base=a; other=b; }
    function record(address who, uint n) external {
        bool ok=base.transferFrom(msg.sender,address(this),n);
        require(ok);
        add(who,n);
    }
    function add(address who,uint x) internal { units[who] += x; }
    function take(address who,uint x) internal { uint old=units[who]; units[who]=old-x; }
    function self(uint x) external { take(msg.sender,x); base.transfer(msg.sender,x); }
    function select(address to,uint x) external { take(msg.sender,x); base.transfer(to,x); }
    function separate(address who,uint x) external { take(who,x); base.transfer(msg.sender,x); }
    function guarded(address who,uint x) external { require(who==msg.sender); take(who,x); base.transfer(msg.sender,x); }
    function optional(bool active,uint x) external { if(active) take(msg.sender,x); base.transfer(msg.sender,x); }
    function differentAsset(uint x) external { take(msg.sender,x); other.transfer(msg.sender,x); }
    function differentQuantity(uint x,uint y) external { take(msg.sender,x); base.transfer(msg.sender,y); }
    function all() external { uint was=units[msg.sender]; delete units[msg.sender]; base.transfer(msg.sender,was); }
    function arbitraryClear(uint x) external { units[msg.sender]=0; base.transfer(msg.sender,x); }
    function stale() external { uint was=units[msg.sender]; take(msg.sender,1); units[msg.sender]=0; base.transfer(msg.sender,was); }
    function twice(uint x) external { take(msg.sender,x); base.transfer(msg.sender,x); base.transfer(msg.sender,x); }
}
contract Ambiguous is Book {
    constructor(Unit a,Unit b) Book(a,b) {}
    function otherOrigin(uint n) external { require(other.transferFrom(msg.sender,address(this),n)); add(msg.sender,n); }
}
contract UncheckedReceipt is Book {
    constructor(Unit a,Unit b) Book(a,b) {}
    function unconfirmed(uint n) external { base.transferFrom(msg.sender,address(this),n); add(msg.sender,n); }
}
contract UncheckedDebit is Book {
    constructor(Unit a,Unit b) Book(a,b) {}
    function wrap(uint n) external { unchecked { units[msg.sender]-=n; } base.transfer(msg.sender,n); }
}
""")
    out=tmp_path/'scan'
    subprocess.run([sys.executable,'-m','scanner','scan',str(src),'--detectors','E2','--static-only',
                    '--output',str(out)],cwd=Path(__file__).resolve().parents[1],check=True)
    rows=json.loads((out/'authorization-graphs.json').read_bytes())['entries']
    def decisions(host,name):
        entry,=[r for r in rows if r['entry']['host']==host and r['entry']['signature'].split('(')[0]==name]
        ds=[d for d in entry['decisions'] if d['kind']=='destination' and d['operands']['scope'][-1]=='S']
        assert ds and all(d['feasible'] for d in ds)
        return ds
    for name in ('self','select','guarded','all'):
        d,=decisions('Book',name)
        assert d['risk']==[False] and 'funded claim consumed' in d['basis_sources']
        assert d['claim_evidence']['origin'] and d['claim_evidence']['debit']!=d['site']
    for name in ('separate','optional','differentAsset','differentQuantity','arbitraryClear','stale','twice'):
        assert all(d['risk']==[True] for d in decisions('Book',name)),name
    for host,name in (('Ambiguous','self'),('UncheckedReceipt','self'),('UncheckedDebit','wrap')):
        d,=decisions(host,name)
        assert d['risk']==[True] and 'claim_evidence' not in d
