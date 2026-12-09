'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { sha, walk } = require('../73-smt-path-feasibility/ast.cjs');
const { compile, sourceUnit } = require('../75-authority-slot-writes/source.cjs');
const { enrich } = require('./stage.cjs');

// Source locations come from this fixture's compiler, just as the production
// Task Builder supplies them. Only the selected relation is provided to enrich.
function check(body, { extra = '', modifier = '', addressName = 'choice' } = {}) {
  const src = Buffer.from(
    [
      'pragma solidity 0.8.4;',
      'contract Fixture {',
      'address private authority;',
      'address private setting;',
      extra,
      'function configure(address ' + addressName + ') external ' + modifier + ' {',
      body,
      '}',
      '}',
    ].join('\n'),
  );
  const tree = compile('0.8.4', src.toString());
  assert.ok(tree, 'fixture must compile');
  const unit = sourceUnit({ sha: sha(src) }, src, tree, 'typed');
  const host = tree.nodes.find((n) => n.name === 'Fixture'),
    entry = host.nodes.find((n) => n.name === 'configure');
  const field = host.nodes.find((n) => n.name === 'setting');
  const writer = host.nodes.find((n) => n.name === 'store') || entry;
  const assign = [...walk(writer)].find(
    (n) => n.nodeType === 'Assignment' && n.leftHandSide.referencedDeclaration === field.id,
  );
  const packet = {
    entry: [unit.sha.slice(0, 12), unit.lineAt(entry), entry.name],
    compiler_entry: { production_contract: host.name, declaring_contract: host.name },
    relations: [
      {
        field: field.name,
        writer: writer.name,
        write: unit.lineAt(assign),
        origin: 'p0',
        declaration: [unit.sha, unit.lineAt(field)],
      },
    ],
  };
  return enrich(packet, unit).source_proofs[0];
}
test('renamed field, modifier and setter across an internal call', () => {
  const r = check('authority = msg.sender; store(endpoint);', {
    addressName: 'endpoint',
    extra:
      'modifier permitted() { require(msg.sender == authority); _; }\nfunction store(address v) internal permitted { setting = v; }',
  });
  assert.equal(r.status, 'proved');
  assert.equal(r.queries.fresh_storage_changed_write_possible.result, 'sat');
});
test('existing authority restricts completion', () => {
  const r = check('setting = choice;', {
    extra: 'modifier gate() { require(authority == msg.sender); _; }',
    modifier: 'gate',
  });
  assert.equal(r.status, 'not_proved');
  assert.equal(r.queries.caller_counterexample.result, 'sat');
});
test('modifier after the body can roll back the write', () => {
  const r = check('setting = choice;', {
    extra: 'modifier post() { _; require(authority == msg.sender); }',
    modifier: 'post',
  });
  assert.equal(r.queries.caller_counterexample.result, 'sat');
});
test('all paths revert, so a vacuous universal implication cannot pass', () => {
  const r = check('setting = choice; require(false);');
  assert.equal(r.queries.changed_write_possible.result, 'unsat');
  assert.equal(r.status, 'not_proved');
});
test('caller can complete without executing the selected assignment', () => {
  const r = check('if (msg.sender == authority) { setting = choice; }');
  assert.equal(r.queries.caller_counterexample.result, 'sat');
});
test('the final value must survive later writes', () => {
  const r = check('setting = choice;\nsetting = authority;');
  assert.equal(r.queries.caller_counterexample.result, 'sat');
  assert.equal(r.status, 'not_proved');
});
test('unknown semantics after the write blocks the proof', () => {
  assert.equal(check('setting = choice;\nassembly { stop() }').status, 'unknown');
});
test('one assignment inside a never-called helper cannot count as a hit', () => {
  assert.equal(
    check('require(choice != address(0));', {
      extra: 'function store(address v) internal { setting = v; }',
    }).status,
    'unknown',
  );
});
test('an explicit custom-error revert after the write is on the normal-exit obligation', () => {
  const r = check('setting = choice; if (msg.sender != authority) revert Denied();', {
    extra: 'error Denied();',
  });
  assert.equal(r.status, 'not_proved');
  assert.equal(r.queries.caller_counterexample.result, 'sat');
});
test('calling the inherited implementation uses the actual override for its internal guard', () => {
  const raw = Buffer.from(
    [
      'pragma solidity 0.8.4;',
      'contract Parent {',
      'address internal slot;',
      'address internal principal;',
      'function checkRole() internal view virtual {}',
      'function configure(address arg) external {',
      'checkRole();',
      'slot = arg;',
      '}',
      '}',
      'contract Child is Parent {',
      'function checkRole() internal view override { require(msg.sender == principal); }',
      '}',
    ].join('\n'),
  );
  const tree = compile('0.8.4', raw.toString()),
    u = sourceUnit({ sha: sha(raw) }, raw, tree, 'typed');
  const state = {
    entry: [u.sha.slice(0, 12), 6, 'configure'],
    compiler_entry: { declaring_contract: 'Parent', production_contract: 'Child' },
    relations: [
      { field: 'slot', writer: 'configure', write: 8, origin: 'p0', declaration: [u.sha, 3] },
    ],
  };
  assert.equal(enrich(state, u).source_proofs[0].status, 'not_proved');
});
