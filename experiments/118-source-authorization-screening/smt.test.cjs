'use strict';

const assert = require('node:assert/strict');
const test = require('node:test');
const {run} = require('./smt.cjs');
const frozen = require('./smt-results.json');

test('SMTChecker reproduces the frozen proof and weakened controls', () => {
  const actual = run();
  assert.equal(actual.experiment_117_priority, 59);
  assert.equal(actual.source_projection_tasks, 6);
  assert.equal(actual.automatic_task_reductions, 0);
  for (const pair of actual.pairs) {
    assert.equal(pair.represented.status, 'proved', pair.id);
    assert.equal(pair.weakened.status, 'unknown', pair.id);
    assert.equal(pair.represented.queries, 1);
    assert.equal(pair.weakened.queries, 1);
  }
  assert.deepEqual(actual, frozen);
});
