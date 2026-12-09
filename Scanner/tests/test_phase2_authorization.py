"""Compile Solidity through the normal CLI and assert each decision and its proof."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scanner.__main__ import main
from scanner.authorization.decider import CreditDecider
from scanner.authorization.semantic_front import CREDIT, DEBIT, OPERATION_AUTHORITY
from scanner.source import canonical, digest

TOKEN = """
interface T {
 function transfer(address,uint) external returns(bool);
 function transferFrom(address,address,uint) external returns(bool);
 function balanceOf(address) external view returns(uint);
}
"""


def scan(source, role=None):
    def answer(_, ctx, question):
        choice = 'yes' if question in (CREDIT, DEBIT) else 'no'
        if question == OPERATION_AUTHORITY:
            choice = role(ctx) if role else None
        return dict(status='fixture' if choice else 'missing_receipt', choice=choice,
                    request_sha256=digest(canonical([ctx,question])))
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        contract = root/'Study.sol'
        contract.write_text('pragma solidity ^0.8.0;\n'+TOKEN+source)
        args = ['scanner','scan',str(contract),'--detectors','E1,E2,E3','--semantic-first',
                '--static-only','--output',str(root/'out')]
        with patch.object(sys,'argv',args), patch.object(CreditDecider,'binary',answer):
            assert main() in (0,2)
        entries = json.loads((root/'out/authorization-graphs.json').read_bytes())['entries']
        return {(r['entry']['signature'].split('(')[0],d['kind']): d for r in entries for d in r['decisions'] if d['feasible']}


class ExchangeEvidence(unittest.TestCase):
    def check(self, rows, methods, decision, expected):
        for method in methods.split():
            with self.subTest(method=method, decision=decision):
                d = rows[method,decision]
                self.assertEqual(d['risk'], [expected is None])
                self.assertEqual({c['operation_kind'] for c in d.get('operation_certificates',[])},
                                 {expected} if expected else set())

    def test_exchange(self):
        rows = scan("""
contract Vault {
 T immutable a; T immutable b; uint rate; mapping(address=>uint) public balanceOf;
 uint public totalSupply; event Transfer(address indexed from,address indexed to,uint value);
 constructor(T x,T y,uint r){a=x;b=y;rate=r;}
 function issue(address to,uint n) internal {totalSupply+=n; balanceOf[to]+=n; emit Transfer(address(0),to,n);}
 function previewDeposit(uint n) public view returns(uint){return n*rate/10;}
 function previewMint(uint n) public view returns(uint){return n*rate;}
 function deposit(uint n,address to) external {require(a.transferFrom(msg.sender,address(this),n));issue(to,previewDeposit(n));}
 function mint(uint n,address to) external {uint x=previewMint(n);require(x>0);require(a.transferFrom(msg.sender,address(this),x));issue(to,n);}
 function dual(uint n,uint m,address to) external {
   require(a.transferFrom(msg.sender,address(this),n)); require(b.transferFrom(msg.sender,address(this),m));issue(to,n+m);}
 function measured(uint n,address to) external {uint old=a.balanceOf(address(this));
   require(a.transferFrom(msg.sender,address(this),n));issue(to,a.balanceOf(address(this))-old);}
 function separate(uint n,uint m,address to,address peer) external {
   require(a.transferFrom(msg.sender,address(this),n)); issue(to,n);
   require(b.transferFrom(msg.sender,address(this),m)); issue(peer,m);}
 function eth(address to) external payable {issue(to,msg.value);}
 function unbacked(uint n) external {issue(msg.sender,n);}
 function unrelated(uint n,uint fee) external {require(a.transferFrom(msg.sender,address(this),fee));issue(msg.sender,n);}
 function mismatch(address payer,address to,uint n) external {require(a.transferFrom(payer,address(this),n));issue(to,n);}
 function wrongPool(address pool,uint n) external {require(a.transferFrom(msg.sender,pool,n));issue(msg.sender,n);}
 function ignored(uint n) external {a.transferFrom(msg.sender,address(this),n);issue(msg.sender,n);}
 function doubleClaim(address x,address y,uint n) external {require(a.transferFrom(msg.sender,address(this),n));issue(x,n);issue(y,n);}
}""")
        for kind in ('ledger credit','issuance'):
            self.check(rows,'deposit mint dual measured separate eth',kind,'principal exchange')
            self.check(rows,'unbacked unrelated mismatch wrongPool ignored doubleClaim',kind,None)
        for method in ('deposit','mint','dual','eth'):
            a = rows[method,'ledger credit']['operation_certificates']
            b = rows[method,'issuance']['operation_certificates']
            self.assertEqual(a,b)
            self.assertEqual(len(a[0]['supporting_effects']['projections']),2)

    def test_position_and_settlement(self):
        rows = scan("""
contract Position {
 T immutable token; T immutable other; mapping(address=>uint) public balanceOf;
 constructor(T a,T b){token=a;other=b;}
 function fund(uint n) external {require(token.transferFrom(msg.sender,address(this),n));balanceOf[msg.sender]+=n;}
 function withdraw(address to,uint n) external {balanceOf[msg.sender]-=n;require(token.transfer(to,n));}
 function measured(address to,uint n) external {uint old=token.balanceOf(address(this));require(token.transfer(to,n));
   balanceOf[msg.sender]-=old-token.balanceOf(address(this));}
 function sweep(address account) external {uint n=balanceOf[account];balanceOf[account]=0;require(token.transfer(account,n));}
 function partialClaim(address account,uint n) external {balanceOf[account]-=n;require(token.transfer(account,n));}
 function divert(address a,address to,uint n) external {balanceOf[a]-=n;require(token.transfer(to,n));}
 function divertedToCaller(address a,uint n) external {balanceOf[a]-=n;require(token.transfer(msg.sender,n));}
 function clearOnly(address a) external {balanceOf[a]=0;}
 function arbitrary(address to,uint n) external {require(token.transfer(to,n));}
 function failed(address a,uint n) external {balanceOf[a]-=n;token.transfer(a,n);}
 function optional(address a,uint n,bool skip) external {balanceOf[a]-=n;if(skip)return;require(token.transfer(a,n));}
 function badAsset(address a,uint n) external {balanceOf[a]-=n;require(other.transfer(a,n));}
}""")
        self.check(rows,'withdraw measured','destination','own position redemption')
        for kind in ('destination','debit'):
            self.check(rows,'sweep partialClaim',kind,'same-account settlement')
            self.check(rows,'divert divertedToCaller failed badAsset',kind,None)
        self.check(rows,'optional clearOnly','debit',None)
        self.check(rows,'arbitrary','destination',None)

    def test_prepaid_remainder(self):
        rows = scan("""
contract Sale {
 T immutable token; T immutable other;
 constructor(T a,T b){token=a;other=b;}
 function eth(uint cost) external payable {payable(msg.sender).transfer(msg.value-cost);}
 function erc(uint n,uint cost) external {require(token.transferFrom(msg.sender,address(this),n));require(token.transfer(msg.sender,n-cost));}
 function wrong(address to,uint cost) external payable {payable(to).transfer(msg.value-cost);}
 function swapped(uint n,uint cost) external {require(token.transferFrom(msg.sender,address(this),n));require(other.transfer(msg.sender,n-cost));}
 function unfunded(uint n,uint cost) external {require(token.transfer(msg.sender,n-cost));}
 function ignored(uint n,uint cost) external {token.transferFrom(msg.sender,address(this),n);require(token.transfer(msg.sender,n-cost));}
 function wrapping(uint cost) external payable {unchecked{payable(msg.sender).transfer(msg.value-cost);}}
}""")
        self.check(rows,'eth erc','destination','prepayment refund')
        self.check(rows,'wrong swapped unfunded ignored wrapping','destination',None)

    def test_delegation(self):
        source = """
contract Managed {
 struct Role {mapping(address=>bool) member; bytes32 admin;}
 mapping(bytes32=>Role) roles; bytes32 constant KEY=keccak256("KEY");
 address owner; bool initialized; mapping(address=>bool) openList; mapping(address=>uint) public balanceOf; T token;
 function initialize(address a) external {require(!initialized);initialized=true;owner=a;}
 function appoint(address a) external {require(msg.sender==owner);roles[KEY].member[a]=true;}
 function join() external {openList[msg.sender]=true;}
 function reduce(address a,uint n) external {require(msg.sender==owner || roles[KEY].member[msg.sender]);balanceOf[a]-=n;}
 function collect(address a,address b,uint n) external {require(roles[KEY].member[msg.sender]);token.transferFrom(a,b,n);}
 function discounted(address a,uint n) external {require(roles[KEY].member[msg.sender]);balanceOf[a]-=n/2;}
 function open(address a,uint n) external {require(openList[msg.sender]);balanceOf[a]-=n;}
}"""
        def role(context):
            delegated = context['delegated_role_domain']
            self.assertIn(delegated['resource'],('holder account','payment account'))
            self.assertEqual(delegated['principal'],'A0')
            self.assertTrue(delegated['scope'] and delegated['credentials'])
            return 'no' if 'discounted' in context['entry'] else 'yes'
        for answer in (role,lambda _: None,lambda _: 'no'):
            rows=scan(source,answer)
            for method,kind in (('reduce','debit'),('collect','payment source'),('collect','destination'),('discounted','debit')):
                d=rows[method,kind]
                self.assertEqual(d['risk'],[method=='discounted' or answer!=role])
                self.assertEqual(d['authority_domain']['principal'],'A0')
                self.assertIn('delegated_role_domain',d['policy_guards'][0])
            self.assertEqual(rows['open','debit']['risk'],[True])
            self.assertNotIn('policy_guards',rows['open','debit'])

    def test_assembly_payment_outcome(self):
        template = '''
library Forward {
 function safeTransferFrom(address t,address a,address b,uint n) internal {
  assembly {
   let ptr := mload(0x40)
   mstore(0x60,n) mstore(0x40,b) mstore(0x2c,shl(96,a))
   mstore(0x0c,0x23b872dd000000000000000000000000)
   if iszero(and(or(eq(mload(0),1),iszero(returndatasize())),call(gas(),t,0,0x1c,0x64,0,0x20))) {
     mstore(0,0x12345678) revert(0x1c,4)
   }
   mstore(0x60,0) mstore(0x40,ptr)
  }
 }
}
contract Bank {
 using Forward for address; address immutable token;
 constructor(T t){token=address(t);}
 mapping(address=>uint) public balanceOf;
 function buy(address to,uint n) external {token.safeTransferFrom(msg.sender,address(this),n);balanceOf[to]+=n;}
}'''
        for change, expected in ((template,'principal exchange'),
                                 (template.replace('eq(mload(0),1)','eq(mload(0),0)'),None),
                                 (template.replace('0x23b872dd','0x23b872dc'),None),
                                 (template.replace('mstore(0x40,b)','mstore(0x40,a)'),None)):
            self.check(scan(change),'buy','ledger credit',expected)

    def test_asset_keyed_rewards(self):
        rows = scan("""
contract Earned {
 mapping(address=>mapping(address=>uint)) public due;
 function settle(address who,T token) external {
   uint n=due[who][address(token)]; due[who][address(token)]=0;
   require(token.transfer(who,n));
 }
 function different(address who,T token,T other) external {
   uint n=due[who][address(token)]; due[who][address(token)]=0;
   require(other.transfer(who,n));
 }
 function reread(address who,T token) external {
   due[who][address(token)]=0;require(token.transfer(who,due[who][address(token)]));
 }
}""")
        for kind in ('debit','destination'):
            self.check(rows,'settle',kind,'same-account settlement')
            self.check(rows,'different reread',kind,None)

    def test_bound_pool(self):
        template = '''
contract PoolBook {
 T immutable token; address POOL pool;
 constructor(T t,address p){token=t;pool=p;}
 mapping(address=>uint) public balanceOf; uint public totalSupply;
 event Transfer(address indexed from,address indexed to,uint n);
 function issue(address to,uint n) internal {totalSupply+=n;balanceOf[to]+=n;emit Transfer(address(0),to,n);}
 function purchase(uint n) external {require(token.transferFrom(msg.sender,pool,n));issue(msg.sender,n);}
 SETTER
}'''
        for qualifier,setter,kind in (('immutable','','principal exchange'),
                                      ('','function set(address p) external {pool=p;}',None)):
            rows=scan(template.replace('POOL',qualifier).replace('SETTER',setter))
            for d in ('ledger credit','issuance'):
                self.check(rows,'purchase',d,kind)
