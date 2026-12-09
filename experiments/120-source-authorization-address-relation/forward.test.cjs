'use strict';

const assert = require('node:assert/strict');
const test = require('node:test');
const {detect} = require('../116-cross-contract-source-authorization/detector.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {makeForward} = require('./forward.cjs');

const source = (path, text) => ({path, text});
const receiver = source('Receiver.sol', `pragma solidity ^0.8.20;
interface IReceiver { function note(uint256 value) external; }
interface ICompatible { function note(uint256 value) external; }
contract Receiver is IReceiver {
  uint256 public latest;
  function note(uint256 value) external { latest = value; }
}`);

function setup(sources, mode = 'typed') {
  const {views} = parseSources(sources);
  assert(views.some(view => view.mode === mode));
  const classify = makeForward(views);
  const {candidates} = detect(sources);
  return function relation(caller, signature, target = 'Receiver') {
    const candidate = candidates.find(item => item.receiver === target && item.signature === 'note(uint256)');
    const edges = candidate?.edges.filter(item => item.caller === caller && item.signature === signature);
    assert.equal(edges?.length, 1, `${caller}.${signature} must have one existing candidate edge to ${target}`);
    return classify(candidate, edges[0]);
  };
}

test('separates typed state, concrete allocation, and explicit interface implementation from clues', () => {
  const producer = source('Producer.sol', `pragma solidity ^0.8.20;
import {Receiver as Destination, IReceiver, ICompatible} from "./Receiver.sol";
contract Base {
  Destination internal primary;
}
contract Producer is Base {
  struct Settings { Destination destination; }
  Settings private settings;
  IReceiver private conforming;
  ICompatible private compatible;
  address private raw;
  address private allocated;
  mapping(uint256 => Destination) private destinations;
  constructor(address target) {
    raw = target;
    allocated = address(new Destination());
  }
  function exact() external { primary.note(1); }
  function nested() external { settings.destination.note(2); }
  function explicitInterface() external { conforming.note(3); }
  function distinctInterface() external { compatible.note(4); }
  function throughCast() external { Destination(raw).note(5); }
  function throughIndex(uint256 key) external { destinations[key].note(6); }
  function throughAllocation() external { Destination(allocated).note(7); }
  function throughAddress() external { raw.call(abi.encodeCall(IReceiver.note, (8))); }
}`);
  const relation = setup([receiver, producer]);
  const expected = {
    'exact()': ['exact_state_type', 'bound'],
    'nested()': ['exact_state_type', 'bound'],
    'explicitInterface()': ['matching_state_interface', 'bound'],
    'distinctInterface()': ['compatible_state_interface', 'clue'],
    'throughCast()': ['cast_state_address', 'clue'],
    'throughIndex(uint256)': ['indexed_state_address', 'clue'],
    'throughAllocation()': ['state_construction', 'bound'],
    'throughAddress()': ['persistent_address', 'clue'],
  };
  for (const [entry, proof] of Object.entries(expected)) {
    const result = relation('Producer', entry);
    assert.deepEqual([result.kind, result.strength], proof, entry);
  }
  const exact = relation('Producer', 'exact()');
  assert.equal(producer.text.slice(exact.declaration.start, exact.declaration.end), 'Destination internal primary');
  assert.equal(producer.text.slice(exact.expression.start, exact.expression.end), 'primary');
  assert.equal(exact.typeDeclaration.path, receiver.path);
  const constructed = relation('Producer', 'throughAllocation()');
  assert.equal(producer.text.slice(constructed.creation.start, constructed.creation.end), 'new Destination()');
});

test('excludes parameters, local shadows, computed addresses, returned addresses and same-call writes', () => {
  const producer = source('Producer.sol', `pragma solidity ^0.8.20;
import {Receiver} from "./Receiver.sol";
contract Provider {
  function read() external view returns (Receiver) { return Receiver(address(this)); }
}
contract Producer {
  Receiver private destination;
  Provider private provider;
  address private raw;
  address private allocated = address(new Receiver());
  uint160 private number;
  function parameter(Receiver destination) external { destination.note(1); }
  function shadow(Receiver input) external { Receiver destination = input; destination.note(2); }
  function temporary(Receiver input) external { destination = input; destination.note(3); delete destination; }
  function decimalCast() external { Receiver(address(number)).note(4); }
  function offset() external { Receiver(address(uint160(raw) + 1)).note(5); }
  function fromReturn() external { Receiver(address(provider.read())).note(6); }
  function localAlias() external { Receiver aliasOfField = destination; aliasOfField.note(7); }
  function transientAllocation() external { (new Receiver()).note(8); }
  function configure(address config) external { allocated = config; }
  function replaceableAllocation() external { Receiver(allocated).note(9); }
}`);
  const relation = setup([receiver, producer]);
  for (const entry of ['parameter(Receiver)', 'shadow(Receiver)', 'temporary(Receiver)', 'decimalCast()',
    'offset()', 'fromReturn()', 'localAlias()', 'transientAllocation()'])
    assert.equal(relation('Producer', entry), null, entry);
  assert.equal(relation('Producer', 'replaceableAllocation()').kind, 'cast_state_address');
});

test('checks lexical scope and preserves a missing-interface cast as a clue in syntax mode', () => {
  const input = source('Combined.sol', `pragma solidity ^0.8.20;
import "./IMissing.sol";
contract Receiver {
  function note(uint256 value) external {}
}
contract ContractWithKnownType {
  Receiver private destination;
  function outer(Receiver input) external {
    { Receiver destination = input; }
    destination.note(1);
  }
  function shadow(Receiver destination) external { destination.note(1); }
  function afterLocal(Receiver input) external { Receiver destination = input; destination.note(1); }
}
contract Missing {
  function note(uint256 value) external {}
}
contract ContractWithMissingType {
  address private destination;
  function throughMissing() external { IMissing(destination).note(1); }
}`);
  const relation = setup([input], 'syntax');
  assert.equal(relation('ContractWithKnownType', 'outer(Receiver)').kind, 'exact_state_type');
  assert.equal(relation('ContractWithKnownType', 'shadow(Receiver)'), null);
  assert.equal(relation('ContractWithKnownType', 'afterLocal(Receiver)'), null);
  assert.equal(relation('ContractWithMissingType', 'throughMissing()', 'Missing').kind, 'cast_state_address');
});

test('follows unique explicit imports to inherited storage in syntax mode', () => {
  const base = source('components/Base.sol', `pragma solidity ^0.8.20;
import {IReceiver} from "../Receiver.sol";
contract Base { IReceiver internal inherited; }
`);
  const producer = source('Producer.sol', `pragma solidity ^0.8.20;
import {Base} from "./components/Base.sol";
import "./VolatileDependency.sol";
contract Child is Base {
  function invoke() external { inherited.note(1); }
  function sameName() external { IReceiver inherited; inherited.note(2); }
}`);
  const relation = setup([receiver, base, producer], 'syntax');
  const origin = relation('Child', 'invoke()');
  assert.equal(origin.kind, 'matching_state_interface');
  assert.equal(origin.declaration.path, base.path);
  assert.equal(relation('Child', 'sameName()'), null);
});

test('keeps a state declaration with an unavailable type as a premise only', () => {
  const producer = source('Producer.sol', `pragma solidity ^0.8.20;
import {IReceiver} from "./Unavailable.sol";
contract Producer {
  IReceiver private inherited;
  function invoke() external { inherited.note(1); }
}`);
  const relation = setup([receiver, producer], 'syntax');
  assert.equal(relation('Producer', 'invoke()').kind, 'unresolved_state_type');
});
