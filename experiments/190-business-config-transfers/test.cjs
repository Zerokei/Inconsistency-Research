'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {compile, sourceUnit} = require('../75-authority-slot-writes/source.cjs');
const {sha} = require('../73-smt-path-feasibility/ast.cjs');
const {analyze} = require('./detector.cjs');

const fixture = `pragma solidity 0.8.25;
interface Token {
  function transfer(address to, uint256 amount) external returns (bool);
  function balanceOf(address account) external view returns (uint256);
}
interface Other { function transfer(address to, uint256 amount) external returns (bool); }
library Forward {
  function safeTransfer(Token asset, address recipient, uint256 amount) internal {
    require(asset.transfer(recipient, amount));
  }
}
library SafeERC20 {
  function safeTransfer(Token asset, address recipient, uint256 amount) internal pure {}
}
contract Example {
  using Forward for Token;
  address payable payee; Token asset; Token otherAsset; address dest; address decoy; Other other;
  address admin; mapping(address => address payable) mine;
  function config(address payable p, Token t, address d, address ignored, Other o, Token alt) public {
    require(msg.sender == admin);
    payee = p; asset = t; dest = d; decoy = ignored; other = o; otherAsset = alt;
  }
  function own(address payable p) external { mine[msg.sender] = p; }
  function pay() external {
    payee.send(1); payee.transfer(2);
    asset.transfer({amount: 3, to: dest});
    asset.safeTransfer({amount: 4, recipient: dest});
    Forward.safeTransfer(asset, dest, 5);
    SafeERC20.safeTransfer(otherAsset, decoy, 6);
    other.transfer(decoy, 7);
    mine[msg.sender].transfer(8);
  }
}`;

function rowsFor(code) {
  const raw = Buffer.from(code);
  const tree = compile('0.8.25', code);
  assert.ok(tree, 'typed fixture');
  const unit = sourceUnit({sha:sha(raw), businessTargets:['Example'], project:'fixture',
    cases:[], revisions:[], added:false, dependency_only:[]}, raw, tree, 'typed');
  return analyze([unit]).B;
}

test('native, ABI and library payments preserve each field role and its caller gate', () => {
  const rows = rowsFor(fixture);
  const config = rows.filter(r => r.entry === 'config');
  const uses = name => config.find(r => r.field === name)?.uses.map(u => u.kind).sort();
  assert.ok(config.every(r => r.status === 'caller_gate_review'));
  assert.deepEqual(uses('payee'), ['native_payment_recipient', 'native_payment_recipient']);
  assert.deepEqual(uses('asset'), ['interface_call', 'settlement_asset', 'settlement_asset', 'settlement_asset']);
  assert.deepEqual(uses('dest'), Array(3).fill('token_payment_recipient'));
  assert.deepEqual(uses('other'), ['interface_call']);
  assert.equal(uses('otherAsset'), undefined);
  assert.equal(uses('decoy'), undefined);
  assert.ok(rows.some(r => r.entry === 'own' && r.field === 'mine[]' && r.keys.includes('c')));
});

test('a wrapper forwarding to a different recipient does not inherit payment semantics', () => {
  const rows = rowsFor(fixture.replace('asset.transfer(recipient, amount)', 'asset.transfer(address(1), amount)'));
  const uses = rows.find(r => r.field === 'dest').uses;
  assert.deepEqual(uses.map(u => u.kind), ['token_payment_recipient']);
});

test('reviewed library summary follows the actual helper and survives formatting or unrelated library edits', () => {
  const sample = require('./manifest.json').samples.find(s => s.production.includes('LinearVesting'));
  const raw = fs.readFileSync(path.resolve(__dirname, '../..', sample.path));
  assert.equal(sha(raw), sample.sha);
  const typed = compile(sample.version, raw.toString());
  const src = sourceUnit({}, raw, typed, 'typed');
  const definitions = typed.nodes.filter(n => ['IERC20','IERC20Permit','Address','SafeERC20'].includes(n.name));
  assert.equal(definitions.length, 4);
  const code = definitions.map(n => src.text(n)).join('\n') + `
    contract Example {
      using SafeERC20 for IERC20;
      IERC20 token; address recipient; address admin;
      function configure(IERC20 t, address p) external {require(msg.sender == admin); token = t; recipient = p;}
      function pay() external {token.safeTransfer(recipient, 3);}
    }`;
  const formatted = code.replace('library SafeERC20 {', 'library SafeERC20 { function extra() internal {}')
    .replace('_callOptionalReturn(token, abi.encodeWithSelector(token.transfer.selector',
      '_callOptionalReturn( /* formatting */ token, abi.encodeWithSelector(token.transfer.selector');
  const fields = rowsFor(formatted).map(r => [r.field, r.uses.map(u => u.kind)]);
  assert.deepEqual(fields, [['token',['settlement_asset']], ['recipient',['token_payment_recipient']]]);
  const redirect = formatted.replace('= target.call{value: value}(data)', '= address(1).call{value: value}(data)');
  assert.notEqual(redirect, formatted);
  assert.deepEqual(rowsFor(redirect), []);
});
