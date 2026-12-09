'use strict';

const assert = require('node:assert/strict');
const test = require('node:test');
const { detect } = require('../116-cross-contract-source-authorization/detector.cjs');
const { makeFilter } = require('./filter.cjs');

function fixture(receiver, methods, options = {}) {
  const calls = methods.map((name) => `receiver.${name}(target);`).join('\n    ');
  const source = { path: 'Combined.sol', text: `pragma solidity ^0.8.25;
// 中文位置
${receiver}
contract Producer {
  Receiver receiver;
  constructor(Receiver target) { receiver = target; }
  function run(address target) external {
    ${calls}
  }
}`, ...options };
  const sources = [source];
  const { candidates } = detect(sources);
  assert.equal(candidates.length, methods.length);
  const classify = makeFilter(sources, candidates);
  return { source, candidates, classify, decisions: new Map(candidates.map((candidate) =>
    [candidate.signature.split('(')[0], classify(candidate)])) };
}

test('defers a leading hard gate with exact receiver evidence and traces the configured address', () => {
  const { source, decisions } = fixture(`contract Receiver {
  address authority;
  uint256 total;
  constructor(address initial) { authority = initial; }
  function accept(address) external {
    require(msg.sender == authority, "caller");
    total++;
  }
  function rotate(address next) external {
    require(authority == msg.sender);
    authority = next;
  }
}`, ['accept']);
  const result = decisions.get('accept');
  assert.equal(result.lane, 'defer');
  assert.equal(result.reason, 'receiver_configured_sender_gate');
  const spans = result.evidence.map(({ start, end }) => source.text.slice(start, end));
  assert(spans.some((span) => span.includes('msg.sender == authority')));
  assert(spans.some((span) => span.includes('authority = initial')));
  assert(spans.some((span) => span.includes('authority = next')));
  assert(result.evidence.every(({ path, startLine, endLine }) =>
    path === source.path && startLine > 2 && endLine >= startLine));
});

test('verifies inherited guards, resolved helper checks and selector-scoped role writers', () => {
  const { decisions } = fixture(`abstract contract Guard {
  address immutable manager;
  mapping(bytes4 => mapping(address => bool)) private allowed;
  error Denied();
  constructor(address administrator) { manager = administrator; }
  function ownerIdentity() internal view returns (address) { return manager; }
  function callerIdentity() internal view returns (address) { return msg.sender; }
  function guardManager() internal view {
    if (ownerIdentity() != callerIdentity()) revert Denied();
  }
  modifier managed() { guardManager(); _; }
  function setMembership(bytes4 operation, address caller, bool active) external managed {
    allowed[operation][caller] = active;
  }
  function entitled(bytes4 operation, address caller) internal view returns (bool) {
    return allowed[operation][caller];
  }
  modifier scoped() { require(entitled(msg.sig, msg.sender)); _; }
}
contract Receiver is Guard {
  uint256 total;
  constructor(address administrator) Guard(administrator) {}
  function accept(address) external scoped { total++; }
  function collect(address) external managed { total++; }
}`, ['accept', 'collect']);
  assert.equal(decisions.get('accept').reason, 'receiver_trusted_role_gate');
  assert.equal(decisions.get('collect').reason, 'receiver_configured_sender_gate');
  assert(decisions.get('accept').evidence.some(({ kind }) => kind === 'receiver_authority_write'));
});

test('defers a concrete role check with indirect guarded writers and retains open membership writes', () => {
  function withEnrollment(enrollment) {
    return fixture(`contract Receiver {
  struct Group { mapping(address => bool) members; bytes4 manager; }
  mapping(bytes4 => Group) groups;
  uint256 total;
  constructor() { add(bytes4(0), msg.sender); }
  function member(bytes4 operation, address account) internal view returns (bool) {
    return groups[operation].members[account];
  }
  function manager(bytes4 operation) internal view returns (bytes4) { return groups[operation].manager; }
  function add(bytes4 operation, address account) internal { groups[operation].members[account] = true; }
  function assign(bytes4 operation, address account) external {
    require(member(manager(operation), msg.sender));
    add(operation, account);
  }
  function assignSeveral(bytes4[] calldata operations, address account) external {
    for (uint256 i; i < operations.length; i++) {
      require(member(manager(operations[i]), msg.sender));
      add(operations[i], account);
    }
  }
  function resign(bytes4 operation) external { groups[operation].members[msg.sender] = false; }
  function perform(address) external { require(member(msg.sig, msg.sender)); total++; }
  ${enrollment}
}`, ['perform']).decisions.get('perform');
  }
  assert.equal(withEnrollment('').reason, 'receiver_role_scope_review');
  assert.equal(withEnrollment('function enroll(bytes4 operation) external { add(operation, msg.sender); }').lane, 'review');
});

test('keeps bypassable, late, no-op and user-controlled checks in review', () => {
  const { decisions } = fixture(`contract Receiver {
  address immutable authority;
  uint256 total;
  mapping(address => bool) allowed;
  mapping(bytes4 => mapping(address => bool)) scoped;
  constructor(address manager) {
    authority = manager;
    scoped[bytes4(0)][manager] = true;
  }
  modifier apparentlyAuthorized() { _; }
  modifier checkedLater() { _; require(msg.sender == authority); }
  modifier mutatesFirst() { total++; _; }
  modifier checkedFirst() { require(msg.sender == authority); _; }
  function disjunction(address target) external { require(msg.sender == authority || target == msg.sender); total++; }
  function branch(address target) external { if (target != address(0)) require(msg.sender == authority); total++; }
  function late(address) external checkedLater { total++; }
  function earlierModifier(address) external mutatesFirst checkedFirst { total++; }
  function nameOnly(address) external apparentlyAuthorized { total++; }
  function afterWrite(address) external { total++; require(msg.sender == authority); }
  function chosenAddress(address target) external { require(msg.sender == target); total++; }
  function selfEnrollment() external { allowed[msg.sender] = true; }
  function publicRole(address) external { require(allowed[msg.sender]); total++; }
  function chosenRole(address target) external { require(scoped[bytes4(bytes20(target))][msg.sender]); total++; }
}`, ['disjunction', 'branch', 'late', 'earlierModifier', 'nameOnly', 'afterWrite', 'chosenAddress', 'publicRole', 'chosenRole']);
  assert([...decisions.values()].every(({ lane }) => lane === 'review'));
});

test('recognizes demonstrably effect-free nonpayable code and retains logs, value and unknown calls', () => {
  const { decisions } = fixture(`contract Receiver {
  uint256 total;
  event Captured(address caller);
  modifier inert() { require(msg.sender != address(0)); _; }
  function evaluate(address target) external inert returns (uint256) {
    if (target != address(0)) return total;
    return 0;
  }
  function acceptValue(address) external payable {}
  function log(address target) external { emit Captured(target); }
  function externalCheck(address target) external { (bool ok,) = target.call(""); require(ok); }
}`, ['evaluate', 'acceptValue', 'log', 'externalCheck']);
  assert.equal(decisions.get('evaluate').reason, 'receiver_no_effect');
  for (const name of ['acceptValue', 'log', 'externalCheck']) assert.equal(decisions.get(name).lane, 'review');
});

test('retains truncated records, imprecise spans and syntax-only receivers', () => {
  const receiver = 'contract Receiver { function accept(address) external {} }';
  const { candidates: [candidate], classify } = fixture(receiver, ['accept']);
  assert.equal(classify({ ...candidate, coverage: { truncated: true } }).reason, 'receiver_source_incomplete');
  assert.equal(classify({ ...candidate, entry: { ...candidate.entry, end: candidate.entry.end - 1 } }).lane, 'review');

  const { decisions } = fixture(`import "./Missing.sol";\n${receiver}`, ['accept']);
  assert.equal(decisions.get('accept').reason, 'receiver_typed_entry_unavailable');
});
