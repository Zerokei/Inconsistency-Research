'use strict';
// Compiler-only, inert regression fixtures. No bytecode is executed.
const assert = require('node:assert/strict');
const {sha} = require('../73-smt-path-feasibility/ast.cjs');
const {compile,sourceUnit} = require('../75-authority-slot-writes/source.cjs');
const {extract} = require('../218-function-semantics/engine.cjs');
const {addEncodedPulls} = require('./encoded-pull.cjs');

const source = `pragma solidity 0.8.4;
interface Asset {
  function balanceOf(address a) external view returns(uint256);
  function allowance(address a,address b) external view returns(uint256);
}
interface Collectible is Asset { function ownerOf(uint256 n) external view returns(address); }
contract Example {
  function record(Asset token,address a,address b,uint256 n) public {
    forward(token,abi.encodeWithSignature("transferFrom(address,address,uint256)",a,b,n));
  }
  function forward(Asset token,bytes memory data) private {
    assembly { let ok := call(gas(),token,0,add(data,32),mload(data),0,0) }
  }
}`;

function check(name, src, count) {
  const tree = compile('0.8.4',src);
  assert.ok(tree, name + ': typed fixture');
  const raw = Buffer.from(src), unit = sourceUnit({sha:sha(raw)},raw,tree,'typed');
  const original = extract([unit],{contract:'Example',function:'record'});
  const ir = addEncodedPulls(original,[unit]);
  const found = ir.effects.filter(e => e.confidence === 'source_bound_encoded_payment_intent');
  assert.equal(found.length,count,name);
  assert.deepEqual(addEncodedPulls(ir,[unit]),ir,name + ': idempotence');
}
check('complete buffer, fungible interface',source,1);
check('same selector on NFT interface',source.replaceAll('Asset token','Collectible token'),0);
check('different selector',source.replace('transferFrom(address,address,uint256)','other(address,address,uint256)'),0);
check('nonstandard input position',source.replace('add(data,32)','add(data,64)'),0);
check('partial buffer',source.replace('mload(data)','32'),0);
check('different length object',source.replace('assembly {','bytes memory other = new bytes(32); assembly {')
    .replace('mload(data)','mload(other)'),0);
check('buffer modified before use',source.replace('assembly {','data[0] = 0; assembly {'),0);
check('encoding alone',source.replace('let ok := call(gas(),token,0,add(data,32),mload(data),0,0)','pop(mload(data))'),0);
console.log('8 IR regression fixtures passed.');
