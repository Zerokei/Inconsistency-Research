'use strict';
// Compiler fixtures only. The helper names carry no token-family evidence.
const assert = require('node:assert/strict');
const {sha} = require('../73-smt-path-feasibility/ast.cjs');
const {compile, sourceUnit} = require('../75-authority-slot-writes/source.cjs');
const {extract} = require('../218-function-semantics/engine.cjs');
const previous = require('../224-encoded-payment-ir/encoded-pull.cjs');
const revised = require('./encoded-pull.cjs');

const helper = `pragma solidity 0.8.4;
library Lib {
  bytes4 constant pull = 0x23b872dd;
  function one(address asset,address dest,uint n) internal {
    (bool ok,) = asset.call(abi.encodeWithSelector(0xa9059cbb,dest,n)); require(ok);
  }
  function two(address asset,address debit,address dest,uint n) internal {
    (bool ok,) = asset.call(abi.encodeWithSelector(pull,debit,dest,n)); require(ok);
  }
}
contract Example {
  function record(address asset,address debit,address dest,uint n) public {
    Lib.two(asset,debit,dest,n);
  }
}`;
const typed = `pragma solidity 0.8.4;
interface Currency {
  function balanceOf(address who) external view returns(uint256);
  function allowance(address who,address whom) external view returns(uint256);
}
contract Example {
  function record(Currency asset,address debit,address dest,uint n) public {
    (bool ok,) = address(asset).call(abi.encodeWithSelector(0x23b872dd,debit,dest,n)); require(ok);
  }
}`;

function check(name, src, additions) {
  const raw = Buffer.from(src);
  const tree = compile('0.8.4', src);
  assert.ok(tree, name);
  const units = [sourceUnit({sha:sha(raw)},raw,tree,'typed')];
  const input = extract(units, {contract:'Example', function:'record'});
  const old = previous.addEncodedPulls(input, units);
  const next = revised.addEncodedPulls(input, units);
  const changes = next.effects.filter((e, i) => JSON.stringify(e) !== JSON.stringify(old.effects[i]));
  assert.equal(changes.length, additions, name);
  if (additions) {
    const [e] = changes;
    assert.equal(e.kind, 'asset_transfer_intent');
    assert.deepEqual([e.from.text, e.to.text, e.amount.text], ['debit','dest','n']);
    assert.equal(e.operator.kind, 'entry_contract');
    assert.equal(e.calldata_layout_verified, true);
  } else {
    assert.deepEqual(old, next, name);
  }
  assert.deepEqual(revised.addEncodedPulls(next, units), next);
}

check('constant selector with independent companion', helper, 1);
check('typed fungible asset', typed, 1);
check('ambiguous NFT signature', typed.replace('interface Currency {',
  'interface Currency { function ownerOf(uint256 n) external view returns(address);'), 0);
check('raw address without fungible evidence', helper.replace('0xa9059cbb','0x00000001'), 0);
check('different selector', helper.replace('0x23b872dd','0x23b872dc'), 0);
check('different field type', helper.replace('pull,debit,dest,n','pull,debit,dest,uint128(n)'), 0);
check('reassigned formal before dispatch', helper.replace('internal {\n    (bool ok,) = asset.call(abi.encodeWithSelector(pull',
  'internal {\n    debit = dest; (bool ok,) = asset.call(abi.encodeWithSelector(pull'), 0);
check('delegatecall', helper.replace('asset.call(abi.encodeWithSelector(pull','asset.delegatecall(abi.encodeWithSelector(pull'), 0);
check('encoding without dispatch', helper.replace('(bool ok,) = asset.call(abi.encodeWithSelector(pull,debit,dest,n)); require(ok);',
  'bytes memory data = abi.encodeWithSelector(pull,debit,dest,n);'), 0);
const split = typed.replace('(bool ok,) = address(asset).call(abi.encodeWithSelector(0x23b872dd,debit,dest,n)); require(ok);',
  'sendBytes(asset,abi.encodeWithSelector(0x23b872dd,debit,dest,n));\n  }\n' +
  '  function sendBytes(Currency token,bytes memory data) private {\n' +
  '    assembly { let ok := call(gas(),token,0,add(data,32),mload(data),0,0) }');
check('unchanged existing split encoder', split, 0);
console.log('10 compiler regression fixtures passed.');
