'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {detect} = require('./detector.cjs');

test('guard rejection respects typed reads, evaluation order, mutations and array bounds', () => {
  const source = `pragma solidity ^0.8.0;
  contract Guards {
    mapping(address=>bool) roles; uint[] values; uint[2] fixedValues;
    function addressTautology(address a) external pure {require(a == address(0) || a != address(0));}
    function addressGate(address a) external pure {require(a != address(0));}
    function contractAddress(address a) external view {require(a == address(this));}
    function mappingGate(address a) external view {require(roles[a]);}
    function mappingRepeated(address a) external view {require(roles[a] || !roles[a]);}
    function differentKeys(address a, address b) external view {require(roles[a] || !roles[b]);}
    function sameKeys(address a, address b) external view {require(a == b);require(roles[a] == roles[b]);}
    function changed(address a) external {require(roles[a]); roles[a] = false; require(roles[a]);}
    function lengthGate() external view {require(values.length != 0);}
    function fixedLength() external view {require(fixedValues.length == 2);}
    function arrayCanRevert(uint i) external view {require(values[i] == values[i]);}
    function arrayGuarded(uint i) external view {require(i < values.length);require(values[i] == values[i]);}
    function shortOr(uint i) external view {require(i >= values.length || values[i] == values[i]);}
    function shortAnd(uint i) external view {if (i < values.length && values[i] != values[i]) revert();}
    function tooLate(uint i) external view {require(values[i] == values[i] || i >= values.length);}
    function unsupported() external view {require(block.timestamp > 0);}
  }`;
  const {views,unresolved} = parseSources([{path:'Guards.sol',text:source,target_scope:null}]);
  assert.deepEqual(unresolved,[]);
  assert.equal(views[0].mode,'typed');
  const result = detect(views);
  assert.equal(result.counts.unsupported,1);
  assert.equal(result.counts.unknown,0);
  assert.deepEqual(result.candidates.map(c=>[c.site.fn.name,c.checks[0].reason]).sort(),[
    ['addressTautology','unsatisfiable_rejection'],['mappingRepeated','unsatisfiable_rejection'],
    ['sameKeys','prefix_implies_continuation'],['fixedLength','unsatisfiable_rejection'],
    ['arrayGuarded','prefix_implies_continuation'],['shortOr','unsatisfiable_rejection'],
    ['shortAnd','unsatisfiable_rejection']
  ].sort());
});
