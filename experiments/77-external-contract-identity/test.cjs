'use strict';
const assert = require('node:assert/strict');
const {
  compile,
  sourceUnit,
} = require('../75-authority-slot-writes/source.cjs');
const { analyze } = require('./detector.cjs');
const code = `pragma solidity ^0.8.0;
interface R { function get() external returns(uint); function notify() external; }
library Num {function dbl(uint x) internal pure returns(uint){return x*2;}}
contract Example {
  using Num for uint;
  R known; uint state; mapping(address=>bool) allowed;
  function dependent(R a) public {state=a.get();}
  function callback(R a,bool b) public {if(b){a.notify();} state=4;}
  function otherBranch(R a,bool b) public {if(b){a.notify();}else{state=4;}}
  function scalar(uint a) public {state=a.dbl();}
  function vetted(address a) public {require(allowed[a]);state=R(a).get();}
  function otherGuard(address a,address b) public {require(allowed[b]);state=R(a).get();}
  function fixedReceiver() public {state=known.get();}
}`;
for (const parseOnly of [true, false]) {
  const tree = compile('0.8.25', code, parseOnly);
  const rows = analyze(
    sourceUnit({ dependency_only: [] }, Buffer.from(code), tree, 'test'),
  );
  const first = (name) => rows.find((e) => e.name === name)?.calls[0];
  assert(first('dependent').evidence.some((e) => e.link === 'value'));
  assert(first('callback').evidence.some((e) => e.link === 'sequence'));
  assert.equal(first('otherBranch').evidence.length, 0);
  assert.equal(first('vetted').gated, true);
  assert.equal(first('otherGuard').gated, false);
  assert.equal(first('scalar'), undefined);
  assert.equal(first('fixedReceiver'), undefined);
}
console.log('typed and syntax-only fixtures passed');
