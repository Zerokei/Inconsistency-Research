'use strict';

const assert = require('node:assert/strict');
const {compiler, walk} = require('../73-smt-path-feasibility/ast.cjs');
const {assess} = require('./authority.cjs');

const digest = 'keccak256(abi.encode(target, data))';
const caller = 'require(msg.sender == authority);';
const signature = 'require(authority != address(0)); require(ecrecover(' + digest + ', v, r, s) == authority);';
const checkQueue = 'require(approved[' + digest + ']);';
const setter = 'function record(bytes32 key) public { ' + caller + ' approved[key] = true; }';
const forward = 'target.call(data);';
const cases = [
  ['free selection', '', forward, 'review'],
  ['fixed target', '', 'authority.call(data);', 'review'],
  ['fixed selector', '', 'target.call(bytes.concat(msg.data, data));', 'fixed_entry_selector'],
  ['variable first bytes', '', 'target.call(bytes.concat(data, msg.data));', 'review'],
  ['immutable role', '', caller + forward, 'fixed_caller_role'],
  ['guard after call', '', forward + caller, 'review'],
  ['conditional role', '', 'if (v > 0) {' + caller + '}' + forward, 'review'],
  ['restricted callback', '', 'if (msg.sender != authority) { revert(); }' + forward, 'fixed_caller_role'],
  ['callback guard has successful branch', '', 'if (msg.sender != authority) { if (v > 0) revert(); }' + forward, 'review'],
  ['signed instruction', '', signature + forward, 'signed_instruction'],
  ['self-selected signer', '', signature.replace('== authority', '== msg.sender') + forward, 'review'],
  ['signature on different bytes', '', signature.replace('target, data', 'target, alternate') + forward, 'review'],
  ['unbound zero signer', '', signature.replace('require(authority != address(0));', '') + forward, 'review'],
  ['payload reassigned after approval', '', signature + 'data = alternate;' + forward, 'review'],
  ['effectful require message', 'function label(bytes memory b) private pure returns(string memory) {b[0] = 0; return "";}',
    signature.replace('== authority);', '== authority, label(data));') + forward, 'review'],
  ['queued instruction', setter, checkQueue + forward, 'queued_instruction'],
  ['public queue writer', setter.replace(caller, ''), checkQueue + forward, 'review'],
  ['queue for different bytes', setter, checkQueue.replace('target, data', 'target, alternate') + forward, 'review'],
];

const sources = Object.fromEntries(cases.map(([_, members, body], i) => [i + '.sol', {content:
  'pragma solidity ^0.8.0; contract C { address immutable authority; mapping(bytes32 => bool) private approved;' +
  'constructor(address officer) {authority = officer;}' + members +
  'function decide(address target, bytes memory data, bytes calldata alternate, uint8 v, bytes32 r, bytes32 s) external {' +
  body + '}}',
}]));
const output = JSON.parse(compiler('0.8.24').compile(JSON.stringify({
  language: 'Solidity', sources, settings: {outputSelection: {'*': {'': ['ast']}}},
})));
assert.ok(!(output.errors || []).some(e => e.severity === 'error'), JSON.stringify(output.errors));
for (const [i, [name, , , expected]] of cases.entries()) {
  const ast = output.sources[i + '.sol'].ast;
  const ctx = {byId: new Map([...walk(ast)].map(n => [n.id, n]))};
  const owner = ast.nodes.find(n => n.nodeType === 'ContractDefinition');
  const func = owner.nodes.find(n => n.name === 'decide');
  const site = [...walk(func.body)].find(n => n.nodeType === 'FunctionCall' && n.expression.memberName === 'call');
  const result = assess([{ctx, func, site, owner}]);
  assert.equal(result.decision === 'review' ? 'review' : result.reason, expected, name);
  if (['free selection', 'fixed target'].includes(name)) assert.equal(result.reason, 'caller_selects_function');
}
console.log(cases.length + ' compiler-backed authorization controls passed');
