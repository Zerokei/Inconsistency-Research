'use strict';
const fs = require('node:fs'), path = require('node:path');
const test = require('node:test'), assert = require('node:assert/strict');
const { Source, compiler, sha } = require('../73-smt-path-feasibility/ast.cjs');
const { check } = require('../73-smt-path-feasibility/check.cjs');
const { Projection } = require('../73-smt-path-feasibility/slice.cjs');
const { Completion } = require('./completion.cjs');
const budget = require('./manifest.json').budget;
const content = fs.readFileSync(path.join(__dirname, 'NormalReturn.sol'), 'utf8');
const output = JSON.parse(compiler('0.8.25').compile(JSON.stringify({
  language: 'Solidity', sources: { 'NormalReturn.sol': { content } }, settings: { outputSelection: { '*': { '': ['ast'] } } },
})));
assert.deepEqual((output.errors || []).filter((e) => e.severity === 'error'), []);
const ctx = new Source(content, output.sources['NormalReturn.sol'].ast, sha(content), '0.8.25');

function locate(label, terminal) {
  const marker = '/*' + label + '*/', start = content.indexOf(marker);
  assert.ok(start >= 0);
  const pos = start + marker.length;
  const owner = ctx.contracts.find((c) => c.name === 'Example');
  const func = owner.nodes.find((f) => f.nodeType === 'FunctionDefinition' && Number(f.src.split(':')[0]) <= pos &&
    Number(f.src.split(':')[0]) + Number(f.src.split(':')[1]) > pos);
  return ctx.locate({ source_sha256: ctx.sha, declaration: owner.name, function: func.name + '()',
    line: content.slice(0, pos).split('\n').length, start_offset: pos }, terminal);
}
function spotsFor(labels) {
  const spots = labels.map((label, i) => locate(label, i === labels.length - 1));
  for (let i = 0; i + 1 < spots.length; i++) {
    const s = spots[i], next = spots[i + 1];
    if (s.site.expression.referencedDeclaration === ctx.contracts.find((c) => c.name === 'IChild').nodes[0].id)
      s.frame.dispatch = { binding: 'conditional_abi_match',
      implementation_source: next.ctx.sha, implementation_declaration: next.owner.name, implementation_line: ctx.ref(next.func).line };
  }
  return spots;
}
function run(labels, expected, extras = {}) {
  const spots = spotsFor(labels);
  const slice = new Completion({ ...budget, ...extras }).path(spots);
  if (expected === 'gap') assert.ok(slice.gap);
  else {
    assert.equal(slice.gap, null, labels.join(' / '));
    assert.equal(check(slice, budget).status, expected, labels.join(' / '));
  }
  return slice;
}
const keep = 'locally_consistent', prune = 'infeasible';
test('root return runs outer modifier, each inner return must also complete', () => {
  const valid = run(['middle','inner','leaf'], keep);
  assert.equal(valid.frames.filter((f) => f.return_checked).length, 3);
  assert.ok(valid.events.some((e) => e.kind === 'condition' && e.stage === 'modifier_after' && e.frame === 0));
  run(['rootFail','inner','leaf'], prune);
  run(['midFail','inner','leaf'], prune);
});
test('inherited modifier storage, modifier argument and conditional placeholder', () => {
  const slice = run(['registered'], keep);
  const guard = slice.guards.find((g) => g.stage === 'modifier_before');
  assert.equal(guard.expression, 'participants[msg.sender] == 1');
  assert.equal(content.slice(guard.at.byte, guard.at.byte + guard.at.length), guard.expression);
  run(['refused'], prune);
  run(['helperGate'], prune);
  run(['skipped'], prune);
  assert.equal(run(['twice'], 'gap').gap, 'modifier_placeholder_count');
});
test('a sibling success and an early business return are distinct', () => {
  run(['rejectedSite'], prune);
  run(['acceptedSite'], keep);
  run(['early'], keep);
});
test('callee may return false normally, and the caller can explicitly reject that value', () => {
  run(['falseOk','leaf'], keep);
  run(['falseRejected','leaf'], prune);
  run(['mustFail'], prune);
  run(['fresh','stale'], keep);
});
test('a successful catch cannot complete the marked child; keep a compatible success clause', () => {
  run(['caughtOnly','trySite','leaf'], prune);
  run(['catchChild','abortingLeaf'], prune);
  run(['earlierCall'], keep);
  const valid = run(['trySite','leaf'], keep);
  assert.ok(valid.events.some((e) => e.kind === 'selected_try_success'));
});
test('sender identity is preserved for internal calls and may change across an external frame', () => {
  run(['inFrame','senderLeaf'], prune);
  run(['nextFrame','senderLeaf'], keep);
});
test('marking one invocation cannot constrain a second invocation of the same source occurrence', () => {
  run(['outerVisit','firstVisit'], keep);
});
test('opaque normal EVM exits and exhausted budgets keep candidates', () => {
  assert.equal(run(['rawExit'], 'gap').gap, 'opaque_control_flow');
  assert.equal(run(['early'], 'gap', { statements: 1 }).gap, 'statement_budget');
});
test('a loop may exit the whole function or reach its continuation', () => {
  assert.ok(run(['loopReturn'], keep).events.some((e) => e.kind === 'loop_summary'));
  run(['loopAbort'], prune);
});
test('a local ABI decode needs its static head even if the external call returned normally', () => {
  const slice = run(['short'], prune);
  assert.ok(slice.events.some((e) => e.kind === 'abi_minimum_bytes' && e.expression === '32'));
});
test('seven late or modifier rejections are new against the frozen prefix checker', () => {
  const cases = [['refused'], ['rootFail','inner','leaf'], ['midFail','inner','leaf'], ['catchChild','abortingLeaf'],
    ['falseRejected','leaf'], ['mustFail'], ['short']];
  for (const labels of cases) {
    const spots = spotsFor(labels);
    assert.notEqual(check(new Projection().path(spots), budget).status, prune);
    assert.equal(check(new Completion(budget).path(spots), budget).status, prune);
  }
});
