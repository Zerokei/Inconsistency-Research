from test_scoped_authorization_bases import scan


def test_mandatory_owner_and_its_resource(tmp_path,monkeypatch):
    source="""pragma solidity ^0.8.0;
interface Asset {function transferFrom(address,address,uint) external returns(bool);}
contract Book {
    uint constant KEY=0xfffffffffffffffffffffffffffffffffffffffffffffffffffefefefefefefe;
    mapping(address=>uint) public balanceOf;
    constructor(){ assembly { sstore(KEY,caller()) } }
    function check() internal view virtual {assembly {if iszero(eq(sload(KEY),caller())) { revert(0,0) }}}
    modifier verified(){check();_;}
    function inverted(address a,uint n) external {
        assembly {if eq(caller(),sload(KEY)) {revert(0,0)}} balanceOf[a]+=n;
    }
    function rotate(address v) external verified { assembly {sstore(KEY,v)} }
    function grant(address a,uint n) external verified { balanceOf[a]+=n; }
    function collect(Asset t,address a,address b,uint n) external verified { t.transferFrom(a,b,n); }
    function shift(address a,address b,uint n) external verified {balanceOf[a]-=n; balanceOf[b]+=n;}
    function optional(address a,uint n,bool flag) external {if(flag)check(); balanceOf[a]+=n;}
}
contract Open is Book {function install(address a) external {assembly {sstore(KEY,a)}}}
contract Override is Book {function check() internal view override {}}
contract Typed {
    address internal gate; mapping(address=>uint) public balanceOf;
    constructor(){gate=msg.sender;}
    modifier permission(){require(msg.sender==gate);_;}
    function grant(address a,uint n) external permission {balanceOf[a]+=n;}
}
contract Reassigned is Typed {function install(address a) external {gate=a;}}
"""
    rows=scan(tmp_path,monkeypatch,source,'E1,E2,E3')
    for host in ('Book','Typed'):
        d,=rows[host,'grant']
        assert d['feasible'] and not any(d['risk']) and d['owner_admission']['guard']
    for host,entry,kind in [('Open','grant','ledger credit'),('Reassigned','grant','ledger credit'),('Override','grant','ledger credit'),
                            ('Book','optional','ledger credit'),('Book','inverted','ledger credit'),('Book','shift','debit'),
                            ('Book','collect','payment source'),('Book','collect','destination')]:
        d,=[d for d in rows[host,entry] if d['kind']==kind]
        assert any(d['risk']) and 'owner_admission' not in d,(host,entry,kind)


def test_payment_is_bound_to_the_credited_account_effect(tmp_path,monkeypatch):
    source="""pragma solidity ^0.8.0;
interface Asset {function transferFrom(address,address,uint) external returns(bool);}
contract Book {
 mapping(address=>uint) public balanceOf; mapping(address=>uint) public shares;
 Asset internal t;
 function post(address a,uint principal) internal {balanceOf[a]+=principal;}
 function nativeFor(address a) external payable {post(a,msg.value);}
 function units(address a) external payable {post(a,msg.value/2);}
 function tokenFor(address a,uint n) external {require(t.transferFrom(msg.sender,address(this),n)); post(a,n);}
 function fee(address a,uint n) external payable {require(msg.value>0); post(a,n);}
 function split(address a,address sink,uint n,uint feeAmount) external {
    require(t.transferFrom(msg.sender,sink,feeAmount));
    require(t.transferFrom(msg.sender,address(this),n));
    post(a,n);
 }
 function tokenFee(address a,uint n,uint f) external {require(t.transferFrom(msg.sender,address(this),f));post(a,n);}
 function toOther(address payee,address a,uint n) external {require(t.transferFrom(msg.sender,payee,n));post(a,n);}
 function third(address payer,address a,uint n) external {require(t.transferFrom(payer,address(this),n));post(a,n);}
 function twice(address a,address b) external payable {post(a,msg.value);shares[b]+=msg.value;}
 function forwarded(address payable dest,address a) external payable {dest.transfer(msg.value);post(a,msg.value);}
}"""
    rows=scan(tmp_path,monkeypatch,source,'E3')
    for entry in ('nativeFor','units','tokenFor','split','fee','tokenFee','toOther','third','twice','forwarded'):
        ds=[d for d in rows['Book',entry] if d['kind']=='ledger credit']
        assert ds,entry
        covered=entry in ('nativeFor','units','tokenFor','split')
        assert all(d['feasible'] and any(d['risk'])!=covered and bool(d.get('principal_payments'))==covered for d in ds),entry
