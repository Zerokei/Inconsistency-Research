'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {sha} = require('../73-smt-path-feasibility/ast.cjs');
const {compile, root, sourceUnit} = require('../75-authority-slot-writes/source.cjs');
const baseline = require('../194-struct-constructor-writes/detector.cjs');
const current = require('./detector.cjs');

function replay() {
  const config = require('./manifest.json');
  const scope = require('../183-business-config-corpus/units.json').find(s => s.path === config.sample.path);
  assert.equal(scope.sha, config.sample.sha256);
  const raw = fs.readFileSync(path.join(root, scope.path));
  assert.equal(sha(raw), scope.sha);
  const unit = sourceUnit({...scope, cases:[], revisions:[], businessTargets:scope.production},
    raw, compile(scope.version, raw.toString()), 'typed');
  const before = baseline.analyze([unit]);
  const after = current.analyze([unit]);
  assert.deepEqual(after.A, before.A);
  assert.deepEqual(after.B.filter(r => r.writeForm !== 'fixed_slot'), before.B);
  const entries = rows => new Set(rows.map(r => JSON.stringify([r.source, r.instance, r.entryLine]))).size;
  return {source:scope.sha, compiler:scope.version, productionContracts:scope.production.length,
    previousEntries:entries(before.B), currentEntries:entries(after.B), rows:after.B};
}

if (require.main === module) process.stdout.write(JSON.stringify(replay(), null, 2) + '\n');
module.exports = {replay};
