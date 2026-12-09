"""Compile the source controls, construct normal decision graphs and solve each coordinate."""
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


def scan(source, detectors, roles=False):
    def fixture(_, ctx, question):
        choice = 'yes' if question in (CREDIT, DEBIT, OPERATION_AUTHORITY) else 'no'
        if ctx.get('delegated_role_domain'):
            choice = 'no'
        return dict(status='fixture', choice=choice, request_sha256=digest(canonical([ctx, question])))

    with TemporaryDirectory() as directory:
        base = Path(directory)
        file = base/'Case.sol'
        file.write_text('pragma solidity ^0.8.0;\n'+source)
        args = ['scanner','scan',str(file),'--detectors',detectors,'--output',str(base/'out'),
                '--semantic-first' if roles else '--static-only']
        with patch.object(sys,'argv',args), patch.object(CreditDecider,'binary',fixture):
            status = main()
        assert status == 0
        data = json.loads((base/'out/authorization-graphs.json').read_bytes())
        return {(r['entry']['host'],r['entry']['signature'].split('(')[0],d['kind']): d
                for r in data['entries'] for d in r['decisions'] if d['feasible']}


class AuthorizationControls(unittest.TestCase):
    def test_dynamic_permit(self):
        template = """
contract TOKEN {
    bytes32 immutable cached;
    uint immutable chain;
    mapping(address=>mapping(address=>uint)) public allowance;
    mapping(address=>uint) public nonces;
    mapping(address=>uint) public balances;
    constructor(){chain=block.chainid; cached=compute();}
    function compute() internal view returns(bytes32){
        return keccak256(abi.encode(keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"),
             keccak256("name"),keccak256("1"),block.chainid,address(this)));
    }
    function domain() public view returns(bytes32){return block.chainid==chain ? cached : compute();}
    function submit(address a,address spender,uint n,uint deadline,uint8 v,bytes32 r,bytes32 s,address to) external {
        require(deadline>=block.timestamp);
        bytes32 h=keccak256(abi.encode(keccak256("Permit(address owner,address spender,uint256 value,uint256 nonce,uint256 deadline)"),
                                      a,spender,n,nonces[a]++,deadline));
        address recovered=ecrecover(keccak256(abi.encodePacked(hex"1901",domain(),h)),v,r,s);
        require(recovered!=address(0) && recovered==a);
        allowance[recovered][spender]=n;
        balances[to]+=n;
    }
}"""
        alias = template.replace('allowance[recovered]', 'require(to==a); allowance[to]')
        branch = template.replace('return block.chainid==chain ? cached : compute();',
                                  'if (block.chainid!=chain) return compute(); return cached;')
        variants = {'Good': template, 'Alias':alias, 'Branched':branch, 'NoOwner':template.replace(' && recovered==a',''),
                    'OtherHost':template.replace('block.chainid,address(this)','block.chainid,msg.sender'),
                    'NoNonce':template.replace('nonces[a]++','nonces[a]'),
                    'PartialCache':template.replace('constructor(){chain=block.chainid;',
                                                    'constructor(bool skip){chain=block.chainid;if(skip)return;'),
                    'BadChain':template.replace('block.chainid==chain','block.chainid!=chain'),
                    'NoExpiry':template.replace('require(deadline>=block.timestamp);',''),
                    'Zero':template.replace('recovered!=address(0) && ','')}
        transfer = template.replace('balances[to]+=n;', 'balances[a]-=n; balances[to]+=n;')
        variants['Transfer'] = transfer
        rows = scan('\n'.join(code.replace('TOKEN',name) for name,code in variants.items()),'E1,E2,E3',roles=True)
        for name in variants:
            d = rows[name,'submit','allowance update']
            self.assertEqual(d['risk'],[name not in ('Good','Alias','Branched','Transfer')],name)
            self.assertEqual('signed_instruction' in d,name in ('Good','Alias','Branched','Transfer'),name)
            kind = 'ledger destination' if name=='Transfer' else 'ledger credit'
            self.assertEqual(rows[name,'submit',kind]['risk'],[True],name)

    def test_policy_maintenance(self):
        base = """
contract ROLEBOOK {
    struct Role {mapping(address=>bool) members; bytes32 admin;}
    mapping(bytes32=>Role) private roles;
    bytes32 constant DISPATCH = keccak256("DISPATCH");
    bool private initialized; address private owner; Pay private coin;
    function init(address a) external {require(!initialized); initialized=true; owner=a;}
    function appoint(address a) external {require(msg.sender==owner); roles[DISPATCH].members[a]=true;}
    function member(bytes32 id,address a) internal view returns(bool){return roles[id].members[a];}
    function caller() internal view returns(address){return msg.sender;}
    function send(address to) external {require(msg.sender==owner || member(DISPATCH,caller()));coin.transfer(to,1);}
    function hashed(address to) external {if (!member(DISPATCH,caller())) revert(); coin.transfer(to,1);}
    function nested(address to) external {
        if (!member(DISPATCH,caller())) {if (msg.sender!=owner) revert();}
        coin.transfer(to,1);
    }
    function collect(address from,address to) external {require(msg.sender==owner); coin.transferFrom(from,to,1);}
    function plain(address to) external {require(msg.sender==owner);coin.transfer(to,1);}
    function externalArm(address to,Gate gate) external {require(msg.sender==owner || gate.allowed(msg.sender));coin.transfer(to,1);}
    function openArm(address to,bool open) external {require(msg.sender==owner || open);coin.transfer(to,1);}
}"""
        variants = {'Book':base,'Resettable':base.replace('initialized=true;',''),
                    'OpenRole':base.replace('require(msg.sender==owner); roles','roles')}
        source='\n'.join(v.replace('ROLEBOOK',k)
                         for k,v in variants.items())
        rows=scan('interface Pay {function transfer(address,uint) external;function transferFrom(address,address,uint) external;}'
                  'interface Gate {function allowed(address) external view returns(bool);}'+source,'E2',roles=True)
        for name in variants:
            for method in ('plain','hashed','send','nested','openArm','externalArm'):
                d=rows[name,method,'destination']
                expected=method in ('openArm','externalArm') or name=='Resettable' or name=='OpenRole' and method!='plain'
                self.assertEqual(d['risk'],[expected],(name,method))
                if expected:
                    self.assertTrue(d.get('filtered_role_guards'))
        for host,method,kind,reason in (
                ('Book','externalArm','destination','unsupported_credential_shape'),
                ('Resettable','plain','destination','unproven_maintenance'),):
            d = rows[host,method,kind]
            self.assertEqual(d['risk'],[True])
            self.assertIn(reason,{guard['reason'] for guard in d['filtered_role_guards']})
        foreign = rows['Book','collect','payment source']
        self.assertEqual(foreign['risk'], [True])
        self.assertEqual(foreign['policy_guards'][0]['review']['choice'], 'no')
        proof=rows['Book','send','destination']['policy_guards'][0]['credentials']
        self.assertEqual({p['kind'] for p in proof},{'member','address'})

    def test_committed_allowance(self):
        source="""
interface Hook {function touch() external;}
library Math {
    function sub(uint a,uint b) internal pure returns(uint){require(b<=a);unchecked{return a-b;}}
}
contract Ledger {
    using Math for uint;
    mapping(address=>uint) public balanceOf;
    mapping(address=>mapping(address=>uint)) public allowance;
    uint public totalSupply;
    function move(address a,address b,uint n) internal {balanceOf[a]-=n; balanceOf[b]+=n;}
    function charge(address a,uint n) internal {allowance[a][msg.sender]=allowance[a][msg.sender].sub(n);}
    function post(address a,address b,uint n) external {move(a,b,n);charge(a,n);}
    function fresh(address a,address b,uint n,Hook h) external {h.touch();move(a,b,n);charge(a,n);}
    function skip(address a,address b,uint n,bool no) external {move(a,b,n);if(no)return;charge(a,n);}
    function stale(address a,address b,uint n,Hook h) external {
        uint old=allowance[a][msg.sender];move(a,b,n);h.touch();allowance[a][msg.sender]=old.sub(n);}
    function burn(address a,uint n) external {charge(a,n);balanceOf[a]-=n;totalSupply-=n;}
    function other(address a,address b,uint n) external {charge(b,n);balanceOf[a]-=n;totalSupply-=n;}
}"""
        rows=scan(source,'E1,E2,E3')
        for method in ('post','fresh','skip','stale'):
            for kind in ('debit','ledger destination'):
                self.assertEqual(rows['Ledger',method,kind]['risk'],[method not in ('post','fresh')],(method,kind))
        for method in ('burn','other'):
            self.assertEqual(rows['Ledger',method,'debit']['risk'],[method!='burn'],method)

    def test_postpayment(self):
        template="""
contract BOOK {
    Coin immutable coin; constructor(Coin c){coin=c;}
    mapping(address=>uint) public balanceOf; bool private busy;
    modifier lock(){require(!busy);busy=true;_;busy=false;}
    function deposit(address to,uint n) external lock {
        balanceOf[to]+=n;
        PAYMENT
    }
}"""
        call='coin.transferFrom(msg.sender,address(this),n)'
        variants={'Exact':template.replace('PAYMENT','require('+call+');'),
                  'WrongAmount':template.replace('PAYMENT','require('+call.replace('this),n','this),n+1')+');'),
                  'WrongPayer':template.replace('PAYMENT','require('+call.replace('msg.sender','to')+');'),
                  'Ignored':template.replace('PAYMENT',call+';'),
                  'NoReturn':template.replace('Coin','NoReturnCoin').replace('PAYMENT',call+';'),
                  'SuccessExit':template.replace('PAYMENT','if (!'+call+') return;'),
                  'Optional':template.replace('PAYMENT','if (to!=msg.sender) require('+call+');'),
                  'Unlocked':template.replace('external lock','external').replace('PAYMENT','require('+call+');'),
                  'OtherEntry':template.replace('modifier lock()', 'function reset() external {busy=false;} modifier lock()')
                                       .replace('PAYMENT','require('+call+');')}
        rows=scan('interface Coin {function transferFrom(address,address,uint) external returns(bool);}'
                  'interface NoReturnCoin {function transferFrom(address,address,uint) external;}' +
                  '\n'.join(s.replace('BOOK',n) for n,s in variants.items()),'E3')
        for name in variants:
            d=rows[name,'deposit','ledger credit']
            self.assertEqual(d['risk'],[name!='Exact'],name)
            self.assertEqual('principal for this credit' in d['basis_sources'],name=='Exact',name)
