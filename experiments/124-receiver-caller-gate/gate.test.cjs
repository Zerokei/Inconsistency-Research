'use strict';
const assert=require('node:assert/strict');
const test=require('node:test');
const {parseSources}=require('../116-cross-contract-source-authorization/source-ast.cjs');
const {makeGate}=require('./gate.cjs');

function inspect(contract) {
  const {views}=parseSources([{path:'Sample.sol',text:'pragma solidity ^0.8.20;\n'+contract}]);
  assert.equal(views[0]?.mode,'typed');
  const view=views[0], rc=view.tree.nodes.find(n=>n.name==='B');
  const entry=rc.nodes.find(n=>n.name==='run');
  return makeGate(views)({receiver:'B',receiverDeclaration:view.location(rc),entry:view.location(entry)});
}
test('configured address, guard in modifier, privileged setter via internal helper',()=>{
  const r=inspect(`contract B {
    address boss; address source; uint count; constructor(){boss=msg.sender;}
    modifier allowed(){if(msg.sender!=source) revert(); _;}
    function set(address a) external {require(msg.sender==boss); write(a);}
    function write(address a) internal {source=a;}
    function run() external allowed {++count;}
  }`);
  assert.equal(r.lane,'defer');
  assert.ok(r.authority.configurationEvidence.some(x=>x.kind==='writer_guard' && x.field==='boss'));
});
test('first public binding and mixed caller permissions stay in review',()=>{
  for (const setter of ['require(source==address(0)); source=a;', 'source=a;']) {
    const r=inspect('contract B {address source; uint n; function set(address a) external {'+setter+'} function run() external {require(msg.sender==source); n++;}}');
    assert.equal(r.reason,'configuration_writers_unproven');
  }
  for (const check of ['require(msg.sender==source || msg.sender==x);','if(msg.sender==x){require(msg.sender==source);}','msg.sender==source;']) {
    assert.equal(inspect('contract B {address immutable source; uint n; constructor(){source=msg.sender;} function run(address x) external {'+check+' n++;}}').lane,'review');
  }
});
test('unguarded shared internal writer and dynamically writable storage',()=>{
  const body='address src; address boss; uint n; constructor(){boss=msg.sender;} function run() external {require(src==msg.sender); n++;}';
  assert.equal(inspect('contract B {'+body+'function write(address x) private {src=x;} function a(address x) external {require(msg.sender==boss);write(x);} function b(address x) external {write(x);} }').lane,'review');
  assert.equal(inspect('contract B {'+body+'function write(address x) external {require(msg.sender==boss);src=x;} function raw(uint x) external {assembly {sstore(0,x)}}}').lane,'review');
});
test('protected and open membership, and caller-keyed accounting',()=>{
  const head='contract B {mapping(address=>bool) allowed; address immutable admin; uint n; constructor(){admin=msg.sender;}';
  const run='function run() external {require(allowed[msg.sender]); n++;}}';
  assert.equal(inspect(head+'function set(address a) external {require(msg.sender==admin); allowed[a]=true;}'+run).reason,'role_scope_needs_review');
  assert.equal(inspect(head+'function set(address a) external {allowed[a]=true;}'+run).reason,'configuration_writers_unproven');
  assert.equal(inspect('contract B {mapping(address=>uint) balances; function run() external {balances[msg.sender]++;}}').authority,undefined);
});
test('guards later in a modifier and inner guards following an effect stay in review',()=>{
  for(const mods of ['afterwards','outer auth']) {
    const r=inspect('contract B {address immutable a; uint n; constructor(){a=msg.sender;} modifier afterwards(){_; require(msg.sender==a);} modifier outer(){n++;_;} modifier auth(){require(msg.sender==a);_;} function run() external '+mods+' {n++;}}');
    assert.equal(r.lane,'review');
  }
});
