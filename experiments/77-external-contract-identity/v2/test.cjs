'use strict';
const assert = require('node:assert/strict');
const {
  compile,
  sourceUnit,
} = require('../../75-authority-slot-writes/source.cjs');
const { analyze } = require('./flows.cjs');
const source = `pragma solidity ^0.8.0;
interface Remote { function child() external view returns(Remote); function val() external view returns(uint); }
interface Sink {function applyValue(uint x, uint y) external;}
library Lib {function sample(Remote f) internal view returns(uint) {return f.child().val();}}
contract Fixture {
  mapping(address=>bool) allowed; mapping(address=>uint) ledger; Sink sink;
  function deliver(uint n) private {sink.applyValue(1,n);}
  function signal(Remote a) public {uint n=Lib.sample(a);deliver(n);}
  function ignored(Remote a) public {Lib.sample(a);deliver(7);}
  function overwritten(Remote a) public {uint n=Lib.sample(a);n=0;deliver(n);}
  function elements(Remote a) public {uint[2] memory v;v[0]=Lib.sample(a);deliver(v[1]);}
  function gated(Remote a) public {require(allowed[address(a)]);uint n=Lib.sample(a);deliver(n);}
  function addressGated(address a) public {require(allowed[a]);uint n=Lib.sample(Remote(a));deliver(n);}
  function pair(Remote a) private view returns(uint,uint){return (Lib.sample(a),99);}
  function separate(Remote a) public {(,uint fixedValue)=pair(a);deliver(fixedValue);}
  function falseSuccess(Remote a) private {try a.val() {} catch {ledger[address(a)]=1;}}
  function failureOnly(Remote a) public {falseSuccess(a);}
  function save(address a) private {ledger[a]=2;}
  modifier checked(Remote a){try a.val(){save(address(a));}catch{} _;}
  function verified() private checked(Remote(msg.sender)) {}
  function callerPath() public {verified();}
}`;
const tree = compile('0.8.25', source);
assert(tree);
const typed = sourceUnit(
  { dependency_only: [] },
  Buffer.from(source),
  tree,
  'typed',
);
const result = analyze(typed),
  paths = (name) => result.entries.find((e) => e.entry === name)?.traces || [];
assert(
  paths('signal').some(
    (t) =>
      t
        .filter((s) => s[0] === 'query')
        .map((s) => s[2])
        .join('/') === 'child/val' && t.at(-1)[3] === 1,
  ),
);
assert(
  paths('callerPath').some(
    (t) =>
      t.some((s) => s[0] === 'modifier') &&
      t.some((s) => s[0] === 'try-success') &&
      t.at(-1)[0] === 'success-write',
  ),
);
for (const name of [
  'ignored',
  'overwritten',
  'elements',
  'separate',
  'addressGated',
  'gated',
  'failureOnly',
])
  assert.equal(paths(name).length, 0, name);
assert.equal(
  analyze({ ...typed, dependency_only: [{ start_line: 1, end_line: 100 }] })
    .entries.length,
  0,
);
console.log(
  'value/argument, successful modifier, unused/overwritten/other index/other tuple/gate/catch and scope controls passed',
);
