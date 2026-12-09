'use strict';
const assert=require('node:assert/strict');
const {parseSources}=require('../116-cross-contract-source-authorization/source-ast.cjs');
const {build,forkMatch}=require('./rank.cjs');
const code=`pragma solidity ^0.8.0;
interface IERC20Demo {function transfer(address,uint) external returns(bool);}
contract Peer {mapping(address=>uint) public seen; function record() external { seen[msg.sender]++; }}
contract Example {
    mapping(address=>mapping(address=>uint)) ledger;
    IERC20Demo first; IERC20Demo second; uint later; Peer immutable peer=new Peer();
    function applyOne(address a,address b) internal {ledger[a][b]++;}
    function rewind(address a,address b) internal {ledger[a][b]--;}
    function submit(address a) public {applyOne(msg.sender,a);}
    function submitMany(address[] calldata items) external {for(uint i=0;i<items.length;i++) applyOne(msg.sender,items[i]);}
    function opposite(address a) public {rewind(a,msg.sender);}
    function choose(address a,bool inc) public {if(inc) {applyOne(msg.sender,a);} else {rewind(a,msg.sender);} later=3;}
    function seq(address a) public {applyOne(msg.sender,a);rewind(a,msg.sender);}
    function sendA(address recipient,uint amount) public {first.transfer(recipient,amount);}
    function sendB(address recipient,uint amount) public {second.transfer(recipient,amount);}
    function refund(address payable recipient) public payable {recipient.transfer(msg.value);}
    function quote(uint units) public view returns(uint){return units*later;}
    function reported() public view returns(uint){return later;}
    function counter() public view returns(uint){return later;}
    function sync() public {later=counter();}
    function dispatch() public {peer.record();}
    function dynamicDispatch(Peer p) public {p.record();}
}`;
const {views,unresolved}=parseSources([{path:'u1',unit:'Example.sol',text:code,target_scope:null}]);
assert.deepEqual(unresolved,[]);assert.equal(views[0].mode,'typed');
const es=build(views);
const e=n=>es.find(v=>v.id.startsWith('Example/'+n+'('));
assert(e('quote') && e('counter') && !e('reported'));
assert.deepEqual([...e('submit').whole.helpers],[...e('submitMany').whole.helpers]);
assert([...e('submit').whole.cells].some(c=>c.endsWith('[msg.sender][a]')));
assert([...e('opposite').whole.cells].some(c=>c.endsWith('[a][msg.sender]')));
assert(![...e('opposite').whole.cells].some(c=>c.endsWith('[msg.sender][a]')));
assert.notDeepEqual([...e('sendA').whole.external],[...e('sendB').whole.external]);
assert.equal(e('sendA').whole.flows.size,1);
assert.notDeepEqual([...e('sendA').whole.flows],[...e('sendB').whole.flows]);
assert([...e('dispatch').whole.cells].some(c=>c.includes('[self@')));
assert(![...e('dispatch').whole.cells].some(c=>c.endsWith('[msg.sender]')));
assert(!e('dynamicDispatch').whole.cells.size);
assert.deepEqual([...e('refund').whole.flows],['native|self>recipient']);
const arms=e('choose').slices.filter(p=>p.kind==='arm');
assert.equal(arms.length,2);
assert(forkMatch(arms[0].branches,arms[1].branches));
assert(!forkMatch(arms[0].branches,arms[0].branches));
assert.notDeepEqual([...arms[0].f.helpers],[...arms[1].f.helpers]);
const after=[...e('choose').slices.find(p=>p.kind==='single').f.write];
assert(after.length && arms.every(arm=>after.every(w=>!arm.f.write.has(w))));
assert(e('seq').slices.some(p=>p.kind==='call-fork'));
assert(!e('seq').slices.some(p=>p.kind==='arm'));
console.log('Checked common helper, call target, ordered keys, native flow, quote/view selection, sibling separation and fork prefix.');
