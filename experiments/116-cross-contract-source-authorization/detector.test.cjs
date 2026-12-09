'use strict';

const assert = require('node:assert/strict');
const test = require('node:test');
const { detect } = require('./detector.cjs');

const source = (path, text, options = {}) => ({ path, text, ...options });

test('resolves imported types and selector forwarding with exact Unicode source spans', () => {
  const receiver = source('Receiver.sol', `pragma solidity ^0.8.20;
interface IReceiver { function record(uint256 amount) external; }
contract Receiver is IReceiver {
  uint256 total;
  function record(uint256 amount) external { total += amount; }
  function read() external view returns (uint256) { return total; }
}`);
  const producer = source('Producer.sol', `pragma solidity ^0.8.20;
import {IReceiver, Receiver} from "./Receiver.sol";
// 中文 🚀
contract Forwarder {
  function forward(address destination, bytes memory request) external {
    (bool ok,) = destination.call(request);
    require(ok);
  }
}
contract Producer {
  IReceiver immutable receiver;
  Forwarder immutable forwarder;
  constructor() {
    receiver = new Receiver();
    forwarder = new Forwarder();
  }
  function run(uint256 amount) external { deliver(amount); }
  function deliver(uint256 amount) internal {
    receiver.record(amount);
    Receiver(address(receiver)).read();
    forwarder.forward(address(receiver), abi.encodeCall(IReceiver.record, (amount)));
  }
}`);
  const { candidates, unresolved } = detect([producer, receiver]);
  const record = candidates.find((candidate) => candidate.signature === 'record(uint256)');
  assert(record);
  assert.equal(record.receiver, 'Receiver');
  assert.equal(record.edges.length, 2);
  const direct = record.edges.find((edge) => edge.mechanism === 'typed');
  const forwarded = record.edges.find((edge) => edge.mechanism === 'call');
  assert.equal(direct.resolution, 'construction_origin');
  assert.equal(forwarded.resolution, 'construction_origin');
  assert.equal(direct.selector, forwarded.selector);
  assert.equal(producer.text.slice(direct.site.start, direct.site.end), 'receiver.record(amount)');
  assert.equal(producer.text.slice(forwarded.site.start, forwarded.site.end), 'destination.call(request)');
  assert(forwarded.ancestors.some((ancestor) => ancestor.signature === 'run(uint256)'));
  assert(record.dependencies.some((dependency) => dependency.kind === 'state_reader' &&
    dependency.signature === 'read()'));
  assert(!candidates.some((candidate) => candidate.signature === 'read()'));
  assert.deepEqual(unresolved, []);
});

test('retains unresolved import hypotheses only for a compatible source operation', () => {
  const producer = source('Producer.sol', `pragma solidity ^0.8.20;
import "./interfaces/IReceiver.sol";
contract Producer {
  address immutable destination;
  constructor(address receiver) { destination = receiver; }
  function send(uint8 amount, address recipient) external {
    IReceiver(destination).record(amount, recipient);
    IReceiver(destination).different(recipient);
  }
  function unused() private { IReceiver(destination).record(uint8(1), address(this)); }
}`);
  const receiver = source('Receiver.sol', `pragma solidity ^0.8.20;
contract Receiver {
  uint8 amount;
  function record(uint8 value, address) external { amount = value; }
  function different(bool) external {}
}`);
  const { candidates, unresolved } = detect([producer, receiver]);
  assert.equal(candidates.length, 1);
  assert.equal(candidates[0].signature, 'record(uint8,address)');
  assert.equal(candidates[0].edges.length, 1);
  const [edge] = candidates[0].edges;
  assert.equal(edge.resolution, 'imported_interface_hypothesis');
  assert(edge.dependencies.some((dependency) => dependency.kind === 'configuration_assignment'));
  assert(unresolved.some((item) => item.reason === 'receiver_binding_unverified'));
});

test('retains configuration and modifiers as evidence and excludes dependency-only roots', () => {
  const input = source('Combined.sol', `pragma solidity ^0.8.20;
contract Book {
  address immutable administrator;
  mapping(uint256 => address) components;
  constructor(address authority) { administrator = authority; }
  function register(uint256 key, address component) external { components[key] = component; }
  function record(uint256 key) external { if (key == 0) revert(); }
}
contract Auth { function check(address member) external pure { require(member != address(0)); } }
contract Producer {
  Book book;
  Auth auth;
  modifier authorized() { auth.check(msg.sender); _; }
  function send(uint256 key) external authorized { book.record(key); }
}
contract Dependency {
  function test(Book book) external { book.record(1); }
}`, { target_scope: { dependency_only_sections: [{ start_line: 15, end_line: 17 }] } });
  const { candidates } = detect([input]);
  const [entry] = candidates.filter((candidate) => candidate.signature === 'record(uint256)');
  assert.equal(entry.edges.length, 1);
  assert.equal(entry.edges[0].caller, 'Producer');
  assert(entry.edges[0].dependencies.some((dependency) => dependency.kind === 'upstream_modifier_call' &&
    dependency.signature === 'check(address)'));
  assert(entry.dependencies.some((dependency) => dependency.kind === 'receiver_configuration' &&
    dependency.signature === 'constructor(address)'));
  assert(entry.dependencies.some((dependency) => dependency.kind === 'receiver_configuration' &&
    dependency.signature === 'register(uint256,address)'));
});
