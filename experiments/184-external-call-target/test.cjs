'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {sha} = require('../73-smt-path-feasibility/ast.cjs');
const {compile,sourceUnit} = require('../75-authority-slot-writes/source.cjs');
const {analyze} = require('./detector.cjs');

function collect(code,version) {
  const bytes = Buffer.from(code);
  const ast = compile(version,code);
  assert.ok(ast);
  const src = sourceUnit({sha:sha(bytes),businessTargets:['C'],project:'local',cases:[],
    revisions:[],added:false,dependency_only:[]},bytes,ast,'typed');
  return analyze([src]).B;
}

test('ABI names and mutability do not filter receivers; an address argument is not a receiver', () => {
  const rows = collect(`pragma solidity 0.8.25;
    interface I { function custom(address p) external payable; function lookup() external view returns(bytes32); }
    library Helper { function custom(address) internal pure {} }
    contract C {
      using Helper for address;
      I a; I b; address payable p; address arg; address lib; I immutable constantTarget;
      constructor(I initial) {constantTarget=initial;}
      function setA(I x) external {a=x;}
      function setB(I x) external {b=x;}
      function setP(address payable x) external {p=x;}
      function setArg(address x) external {arg=x;}
      function setLib(address x) external {lib=x;}
      function spend() external {a.custom{value:1}(arg); p.call{value:1}(""); lib.custom();}
      function read() external view returns(bytes32) {return b.lookup();}
      function raw(bytes calldata d) external {p.delegatecall(d); p.staticcall(d);}
    }`, '0.8.25');
  assert.deepEqual(rows.map(r=>r.entry).sort(),['setA','setB','setP']);
  assert.equal(rows.find(r=>r.entry==='setP').uses.length,3);
});

test('legacy call options still resolve to the original receiver', () => {
  const rows = collect(`pragma solidity 0.5.17;
    interface I { function perform() external payable; }
    contract C {
      I a; address payable b;
      function set(I x, address payable y) external {a=x; b=y;}
      function use() external {a.perform.value(1)(); b.call.gas(10000).value(1)("");}
    }`, '0.5.17');
  assert.deepEqual(rows.map(r=>r.field).sort(),['a','b']);
});
