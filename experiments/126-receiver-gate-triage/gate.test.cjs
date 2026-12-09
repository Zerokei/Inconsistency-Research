'use strict';
const assert=require('node:assert/strict');
const test=require('node:test');
const {parseSources}=require('../116-cross-contract-source-authorization/source-ast.cjs');
const {makeGate}=require('./gate.cjs');
function inspect(text) {
  const {views}=parseSources([{path:'Example.sol',text:'pragma solidity ^0.8.20;\n'+text}]);
  const v=views[0];
  assert.equal(v.mode,'typed');
  const rc=v.tree.nodes.find(n=>n.name==='B');
  return makeGate(views)({receiver:'B',receiverDeclaration:v.location(rc),
    entry:v.location(rc.nodes.find(n=>n.name==='run'))});
}
const start='contract B {mapping(address=>uint) roles; uint counter; constructor(){roles[msg.sender]=1;} modifier auth(){require(roles[msg.sender]==1);_;}';
const end='function run() external auth {counter++;}}';
test('self-administered numeric membership excludes an unregistered direct caller',()=>{
  const r=inspect(start+'function grant(address a) external auth {roles[a]=1;} function revoke(address a) external auth {roles[a]=0;}'+end);
  assert.equal(r.tier,'verified_nonmember'); assert.equal(r.writers.length,3);
});
test('public registration, including an indirect writer, stays in first pass',()=>{
  for(const code of ['function join() external {roles[msg.sender]=1;}',
    'function join() external {add(msg.sender);} function add(address a) private {roles[a]=1;}']) {
    assert.equal(inspect(start+code+end).tier,'primary');
  }
});
test('incomplete proof of membership administration produces a secondary task',()=>{
  const r=inspect(start+'function get() external view returns(uint){return roles[msg.sender];}'+end);
  assert.equal(r.tier,'configuration_review');
});
test('gates before an unrelated parameterized modifier and behind a read-only wrapper',()=>{
  const r=inspect(`contract B {address admin; uint n; modifier ready(){require(n!=0);_;}
  modifier allowed(){require(msg.sender==admin);_;} modifier valid(uint x){require(x>0);_;}
  function run(uint x) external ready allowed valid(x) {n++;}}`);
  assert.equal(r.tier,'configuration_review');
});
test('dead comparisons, permissive branches and caller-keyed balances are retained',()=>{
  for(const check of ['admins[msg.sender]==1;', 'require(admins[msg.sender]==1 || flag);',
      'require(admins[msg.sender]!=1);','require(balances[msg.sender]>0);',
      'if(flag){require(admins[msg.sender]==1);}', 'require(admins[tx.origin]==1);']) {
    const r=inspect('contract B {mapping(address=>uint) admins; mapping(address=>uint) balances; bool flag; uint n; function run() external {'+check+' n++;}}');
    assert.equal(r.tier,'primary',check);
  }
});
test('fixed-slot Yul comparison must actually revert',()=>{
  for(const [reject,expected] of [['revert(0,0)','configuration_review'],['mstore(0,0)','primary']]) {
    const r=inspect('contract B {uint private constant SLOT=123; uint n; function run() external {assembly {if iszero(eq(caller(),sload(not(SLOT)))) {'+reject+'}} n++;}}');
    assert.equal(r.tier,expected);
  }
});
test('an outer modifier with an alternate successful side-effect path prevents postponement',()=>{
  const r=inspect(`contract B {address admin; bool flag; uint n; modifier branch(){if(flag){_;}else{n++;}}
  modifier allowed(){require(msg.sender==admin);_;} function run() external branch allowed {n++;}}`);
  assert.equal(r.tier,'primary');
});
test('membership closure permits nested isolated arithmetic, and retains opaque library storage',()=>{
  const role=start+'function grant(address a) external auth {roles[a]=1;} function compute(uint n) external {counter=L.compute(n);}'+end;
  const arithmetic='library L {function compute(uint n) internal pure returns(uint){return twice(n);} function twice(uint n) private pure returns(uint){return n+n;}}';
  assert.equal(inspect(arithmetic+role).tier,'verified_nonmember');
  const opaque='library L {function compute(uint n) internal returns(uint){assembly{sstore(0,n)} return n;}}';
  assert.equal(inspect(opaque+role).tier,'configuration_review');
});
