'use strict';

const assert = require('node:assert/strict');
const { test } = require('node:test');
const { parseSources } = require('../116-cross-contract-source-authorization/source-ast.cjs');
const { makeFeatures } = require('./features.cjs');

function fixture(text, { extra = [], mode = 'typed', declaration = 'Receiver' } = {}) {
  const { views } = parseSources([{ path: 'Receiver.sol', text }, ...extra]);
  const view = views.find(({ path }) => path === 'Receiver.sol');
  assert.equal(view?.mode, mode);
  const receiver = view.tree.nodes.find((node) => node.nodeType === 'ContractDefinition' && node.name === 'Receiver');
  const owner = views.flatMap(({ tree, location }) => tree.nodes.map((node) => ({ node, location })))
    .find(({ node }) => node.nodeType === 'ContractDefinition' && node.name === declaration);
  const entry = owner.node.nodes.find((node) => node.nodeType === 'FunctionDefinition' && node.name === 'inspect');
  const { path, start } = view.location(receiver);
  return makeFeatures(views)({ entry: owner.location(entry), receiverDeclaration: { path, start } });
}

function counts(profile, expected, scope = 'direct') {
  for (const [name, value] of Object.entries(expected)) assert.equal(profile[scope + name], value, scope + name);
}

test('profiles keyed writes, clears, and scalar writes without disclosing source identities', () => {
  const profile = fixture(`pragma solidity ^0.8.0;
    // 原始偏移
    contract Receiver {
      mapping(address => uint256) counts;
      mapping(address => mapping(address => uint256)) nested;
      uint256[] values;
      uint256 setting;

      function inspect(address account, uint256 position, uint256 amount) public {
        address aliasAccount = account;
        counts[aliasAccount] = amount;
        delete counts[account];
        counts[msg.sender]++;
        nested[address(this)][msg.sender] += amount;
        counts[address(0)] = 0;
        values[position] -= 1;
        counts[account] = counts[account] - amount;
        counts[account] = 0;
        values.push(amount);
        setting = amount;
        setting = uint256(0);
      }
    }
  `);
  const expected = {
    StorageWrites: 11, DistinctStorageRoots: 4, ParameterKeyWrites: 5, ParameterAddressKeyWrites: 4,
    SenderKeyWrites: 2, SelfKeyWrites: 1, OtherKeyWrites: 1, UnknownKeyWrites: 0,
    ParameterKeyAssignments: 3, ParameterKeyDeletes: 1, ParameterKeyIncrements: 0, ParameterKeyDecrements: 2,
    ParameterAddressKeyDecrements: 1, ParameterAddressKeyZeroAssignments: 1,
    Appends: 1, ScalarAssignments: 2, ParameterValueScalarAssignments: 1, ZeroAssignments: 3,
    Deletes: 1, Increments: 2, Decrements: 2, ExternalCalls: 0, ContractCreations: 0,
  };
  counts(profile, expected);
  counts(profile, expected, 'reachable');
  assert.equal(profile.unknown, false);
  assert.ok(Object.values(profile).every((value) => ['boolean', 'number'].includes(typeof value)));
});

test('binds named arguments, modifiers and storage references across resolved local helpers', () => {
  const profile = fixture(`pragma solidity ^0.8.0;
    import './Base.sol';
    contract Receiver is Base {
      struct Record { uint256 count; }
      mapping(address => Record) items;

      function inspect(address account, uint256 amount) public tracked(account) {
        update({amount: amount, account: account});
        update({amount: amount, account: msg.sender});
        super.note(address(this));
      }

      function update(address account, uint256 amount) private {
        Record storage item = items[account];
        set(item, amount);
      }

      function set(Record storage item, uint256 amount) internal {
        item.count = amount;
      }
    }
  `, { extra: [{ path: 'Base.sol', text: `pragma solidity ^0.8.0;
    contract Base {
      mapping(address => uint256) history;
      mapping(address => bool) seen;

      modifier tracked(address account) {
        history[account]--;
        _;
      }

      function note(address account) internal {
        seen[account] = true;
      }
    }
  ` }] });
  counts(profile, { StorageWrites: 0, DistinctStorageRoots: 0 });
  counts(profile, {
    StorageWrites: 3, DistinctStorageRoots: 3, ParameterKeyWrites: 2, ParameterKeyAssignments: 1,
    ParameterAddressKeyWrites: 2, ParameterKeyDecrements: 1, ParameterAddressKeyDecrements: 1,
    ParameterAddressKeyZeroAssignments: 0, SenderKeyWrites: 1, SelfKeyWrites: 1,
  }, 'reachable');
  assert.equal(profile.unknown, false);
});

test('does not count numeric keys cast from an address or modified local values as direct address provenance', () => {
  const profile = fixture(`pragma solidity ^0.8.0;
    contract Receiver {
      mapping(address => uint256) sums;
      mapping(uint160 => uint256) numbers;
      uint256 setting;
      bool enabled;

      function inspect(address account, uint256 amount) public {
        numbers[uint160(account)] = amount;
        address aliasAccount = account;
        aliasAccount = msg.sender;
        sums[aliasAccount] = 1;
        (, setting, enabled) = (1, amount, false);
      }
    }
  `);
  counts(profile, {
    StorageWrites: 3, DistinctStorageRoots: 4, ParameterKeyWrites: 1, ParameterAddressKeyWrites: 0,
    ParameterAddressKeyDecrements: 0, ParameterAddressKeyZeroAssignments: 0, UnknownKeyWrites: 1,
    ScalarAssignments: 1, ParameterValueScalarAssignments: 1, ZeroAssignments: 1,
  });
  assert.equal(profile.storageUnresolved, true);
  assert.equal(profile.unknown, true);
});

test('distinguishes external calls, contract creation and a memory allocation', () => {
  const profile = fixture(`pragma solidity ^0.8.0;
    contract Peer { function touch() external {} }
    contract Receiver {
      function inspect(Peer peer, address payable account, function () external callback) public {
        peer.touch();
        account.call{value: 0}("");
        account.transfer(0);
        callback();
        new Peer();
        new uint256[](1);
      }
    }
  `);
  counts(profile, { ExternalCalls: 4, ContractCreations: 1, StorageWrites: 0 });
  assert.equal(profile.unknown, false);
});

test('counts append and assignment sites with the same starting offset and one storage root', () => {
  const profile = fixture(`pragma solidity ^0.8.0;
    contract Receiver {
      uint256[] values;
      function inspect(uint256 amount) public {
        values.push() = amount;
        values.pop();
      }
    }
  `);
  counts(profile, { StorageWrites: 3, DistinctStorageRoots: 1, Appends: 1, ScalarAssignments: 0 });
  assert.equal(profile.unknown, false);
});

test('does not count legacy call options as separate calls', () => {
  const profile = fixture(`pragma solidity 0.5.16;
    contract Receiver {
      bytes data;
      function inspect(address payable account) public {
        account.call.gas(100).value(0)("");
        data.push(bytes1("a"));
      }
    }
  `);
  counts(profile, { ExternalCalls: 1, StorageWrites: 1, Appends: 1 });
  assert.equal(profile.unknown, false);
});

test('leaves recursive and assembly effects, and unresolved storage-return aliases, explicit', () => {
  const profile = fixture(`pragma solidity ^0.8.0;
    contract Receiver {
      struct Record { uint256 count; }
      Record item;
      function inspect() public {
        repeat();
        storageRef().count = 1;
        assembly { pop(1) }
      }
      function repeat() private { repeat(); }
      function storageRef() internal view returns (Record storage) { return item; }
    }
  `);
  counts(profile, { StorageWrites: 0, ExternalCalls: 0 });
  assert.equal(profile.helperUnresolved, true);
  assert.equal(profile.storageUnresolved, true);
  assert.equal(profile.externalCallUnresolved, true);
  assert.equal(profile.unknown, true);
});

test('keeps syntax-only facts when an unregistered import prevents semantic analysis', () => {
  const profile = fixture(`pragma solidity ^0.8.0;
    import 'Unavailable.sol';
    contract Receiver {
      mapping(address => bool) flags;
      uint256 value;

      function inspect(address account, uint256 amount) public {
        flags[account] = true;
        value = amount;
        writeFlag(account);
        account.call("");
        account.opaque();
      }
      function writeFlag(address account) private { delete flags[account]; }
    }
  `, { mode: 'syntax' });
  counts(profile, { StorageWrites: 2, ParameterAddressKeyWrites: 1, ParameterValueScalarAssignments: 1, ExternalCalls: 1 });
  counts(profile, { StorageWrites: 3, ParameterAddressKeyWrites: 2, ParameterKeyDeletes: 1 }, 'reachable');
  assert.equal(profile.syntaxLimited, true);
  assert.equal(profile.helperUnresolved, true);
  assert.equal(profile.externalCallUnresolved, true);
  assert.equal(profile.unknown, true);
});

test('preserves the distinction between a missing entry and an entry with zero observed writes', () => {
  const profile = makeFeatures([])({});
  assert.equal(profile.entryUnavailable, true);
  assert.equal(profile.unknown, true);
  counts(profile, { StorageWrites: 0, DistinctStorageRoots: 0 });
});
