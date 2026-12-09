'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {detect} = require('./detector.cjs');

test('direct and mediated role checks, intrinsic and path-dependent rejection, opposite branch polarities',()=>{
 const text = `pragma solidity ^0.8.0; contract Role {
  mapping(address=>bool) roles;
  function has(address a) external view returns(bool) {return roles[a];}
  function enforce(address a) external view {require(roles[a]);}
 }
 contract C { Role role; address owner; uint count;
 modifier dropped(){msg.sender==owner;_;}
 modifier externalDrop(){role.has(msg.sender);_;}
 modifier enforced(){role.enforce(msg.sender);_;}
 function update(uint x) external dropped {require(x>0 || x<=4); count=x;}
 function normal(uint x) external enforced {if(x>4) revert(); count=x;}
 function impossible(uint x) external {if(x<1 && x>=1) revert(); count=x;}
 function repeat(address who) external {require(who==owner); require(who==owner);count++;}
 }`;
 const {views,unresolved} = parseSources([{path:'C.sol',text,target_scope:null}]);
 assert.deepEqual(unresolved,[]);
 const res=detect(views);
 assert.deepEqual(res.candidates.map(c=>[c.site.fn.name,c.checks[0].reason]).sort(),[
 ['dropped','unused_identity_value'],['externalDrop','unused_identity_value'],
 ['impossible','unsatisfiable_rejection'],['repeat','prefix_implies_continuation'],['update','unsatisfiable_rejection']
 ].sort());
});
