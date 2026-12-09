'use strict';

const assert = require('node:assert/strict');
const test = require('node:test');
const { Source, compiler, sha } = require('../../../../73-smt-path-feasibility/ast.cjs');
const { Conditions } = require('./conditions.cjs');
const { evaluate } = require('./run.cjs');
const { budget } = require('../../../../74-smt-normal-return/manifest.json');

function locate(contents, owner, caller) {
  const code = 'pragma solidity 0.8.25;\n' + contents;
  const result = JSON.parse(compiler('0.8.25').compile(JSON.stringify({
    language: 'Solidity', sources: { 'Example.sol': { content: code } },
    settings: { outputSelection: { '*': { '': ['ast'] } } },
  })));
  const errors = (result.errors || []).filter((e) => e.severity === 'error');
  assert.deepEqual(errors.map((e) => e.message), []);
  const ctx = new Source(code, result.sources['Example.sol'].ast, sha(code), '0.8.25');
  const marker = '/*' + caller + '*/';
  const index = code.indexOf(marker);
  assert.ok(index >= 0);
  return ctx.locate({ declaration: owner, function: caller + '()', start_offset: index + marker.length,
    line: code.slice(0, index).split('\n').length }, true);
}

test('resolves an overridden modifier and records the assumed concrete receiver', () => {
  const spot = locate(`
    abstract contract Base {
      function permission() internal view virtual returns (bool) { return true; }
      modifier gate() virtual { _; }
      function entry() external gate { address(this)./*entry*/call(""); }
    }
    contract Derived is Base {
      function permission() internal view override returns (bool) { return false; }
      modifier gate() override { require(permission()); _; }
    }
  `, 'Base', 'entry');
  const result = evaluate([spot], budget);
  assert.equal(result.assumed_receivers[0].contract, 'Derived');
  assert.equal(result.reason, 'conditional_incompatibility');
  assert.equal(result.status, 'unknown');
  assert.ok(result.guards.some((g) => g.expression === 'permission()'));
});

test('keeps incompatible implementations open when the receiver is ambiguous', () => {
  const spot = locate(`
    abstract contract Parent {
      modifier gate() virtual { _; }
      function entry() external gate { address(this)./*entry*/call(""); }
    }
    contract Permissive is Parent {}
    contract Restrictive is Parent {
      modifier gate() override { require(false); _; }
    }
  `, 'Parent', 'entry');
  const result = evaluate([spot], budget);
  assert.equal(result.status, 'unknown');
  assert.equal(result.reason, 'unresolved_modifier');
});

test('keeps a statically qualified base modifier separate from virtual lookup', () => {
  const spot = locate(`
    contract Base { modifier gate() virtual { _; } }
    contract Derived is Base {
      modifier gate() override { require(false); _; }
      function entry() external Base.gate { address(this)./*entry*/call(""); }
    }
  `, 'Derived', 'entry');
  const reader = new Conditions(budget);
  const slice = reader.path([spot]);
  const location = slice.frames[0].modifiers[0].definition;
  assert.equal(reader.assumedReceivers.size, 0);
  assert.equal(location.line, 3);
  assert.equal(slice.gap, null);
});

function batch(following) {
  return locate(`
    contract Example {
      function batch(uint256[] calldata amounts) external payable {
        bytes[] memory data = new bytes[](amounts.length);
        uint256 acc;
        for (uint256 i; i < amounts.length; ++i) {
          unchecked { acc += amounts[i]; }
          bool success;
          (success, data[i]) = address(this)./*batch*/call("");
          ${following}
        }
        require(msg.value == acc);
      }
    }
  `, 'Example', 'batch');
}

test('binds the selected iteration status and keeps a post-loop amount predicate', () => {
  const result = evaluate([batch('require(success);')], budget);
  assert.equal(result.status, 'conditional');
  assert.ok(result.events.some((e) => e.kind === 'selected_iteration_checked'));
  assert.ok(result.events.some((e) => e.kind === 'condition' && e.expression === 'success'));
  assert.ok(result.events.some((e) => e.kind === 'condition' && e.expression === 'msg.value == acc'));
  assert.equal(evaluate([batch('require(!success);')], budget).status, 'infeasible');
});

test('preserves later iterations when continue may skip the source check', () => {
  const result = evaluate([batch('if (success) continue; require(!success);')], budget);
  assert.notEqual(result.status, 'infeasible');
  assert.ok(!result.events.some((e) => e.kind === 'selected_iteration_checked'));
});

test('short-circuits a guard without insisting on an unexecuted helper', () => {
  const spot = locate(`
    contract Example {
      function readFlag() internal pure returns(bool) { revert(); }
      function entry() external {
        address(this)./*entry*/call("");
        require(true || readFlag());
      }
    }
  `, 'Example', 'entry');
  assert.notEqual(evaluate([spot], budget).status, 'infeasible');
});
