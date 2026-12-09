'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {gunzipSync} = require('node:zlib');
const {sha} = require('../73-smt-path-feasibility/ast.cjs');
const {compile, sourceUnit, root} = require('../75-authority-slot-writes/source.cjs');
const manifest = require('./manifest.json');
const baseline = require(manifest.baseline);
const current = require('./detector.cjs');
const read = name => fs.readFileSync(path.resolve(__dirname, name));
const key = row => sha(JSON.stringify([row.source, row.instance, row.entryLine, row.entry]));

function collect(sample) {
  const bytes = fs.readFileSync(path.join(root, sample.path));
  assert.equal(sha(bytes), sample.sha);
  const tree = compile(sample.version, bytes.toString());
  assert.ok(tree, sample.path);
  const unit = sourceUnit({sha:sample.sha, project:sample.project, businessTargets:sample.production,
    cases:[], revisions:[], added:false, dependency_only:sample.target_scope?.dependency_only_sections || []},
  bytes, tree, 'typed');
  const old = baseline.analyze([unit]);
  const updated = current.analyze([unit]);
  assert.deepEqual(updated.A, old.A);
  for (const row of old.B) {
    const extended = updated.B.find(r => key(r) === key(row) && r.field === row.field &&
      r.writeLine === row.writeLine && r.origin === row.origin && r.status === row.status);
    assert.ok(extended, 'lost a previous write');
    for (const use of row.uses) assert.ok(extended.uses.some(u => JSON.stringify(u) === JSON.stringify(use)));
  }
  return {sample, old:old.B, updated:updated.B};
}

function evaluate(ref, {sample, old, updated}) {
  const id = key({source:sample.sha, ...ref});
  assert.equal(ref.key, id);
  assert.ok(!old.some(r => key(r) === id), 'expected to be absent in 189');
  const row = updated.find(r => key(r) === id && r.field === ref.field && r.writeLine === ref.write &&
    r.declaration[0] === sample.sha && r.declaration[1] === ref.declaration && r.status === 'candidate' &&
    ref.uses.every(u => r.uses.some(v => v.source === sample.sha && u.line === v.line &&
      u.kind === v.kind && u.function === v.function)));
  assert.ok(row, 'missing matching field or payment use for #' + ref.gt + ' ' + ref.entry);
  return {gt:ref.gt, entry:ref.entry, key:id, field:row.field, write:row.writeLine, uses:row.uses};
}

function replay() {
  assert.equal(sha(gunzipSync(read(manifest.registry_snapshot))), manifest.registry_sha256);
  assert.equal(sha(read(manifest.scope)), manifest.scope_sha256);
  assert.equal(sha(read(manifest.baseline)), manifest.baseline_sha256);
  for (const [name, digest] of Object.entries(manifest.files)) assert.equal(sha(read(name)), digest, name);
  const scopes = JSON.parse(read(manifest.scope));
  for (const sample of manifest.samples) {
    const scope = scopes.find(u => u.sha === sample.sha && u.project === sample.project);
    for (const [k, v] of Object.entries(sample)) assert.deepEqual(scope[k], v);
  }
  const runs = manifest.samples.map(collect);
  const refs = require('./reference.json');
  const oldInventory = require('../185-aggregate-address-writes/inventory.json');
  const results = runs.map(run => {
    const {sample, old, updated} = run;
    const oldKeys = [...new Set(old.map(key))].sort();
    assert.deepEqual(oldKeys, oldInventory.filter(r => r.source === sample.sha).map(r => r.key).sort());
    const matches = refs.filter(r => sample.production.includes(r.instance)).map(ref => evaluate(ref, run));
    const matched = new Set(matches.map(m => m.key));
    const other = updated.filter(r => !matched.has(key(r))).map(r => ({
      key:key(r), instance:r.instance, entry:r.entry, field:r.field, status:r.status,
    }));
    return {source:sample.sha, old_entries:oldKeys.length, new_entries:new Set(updated.map(key)).size, matches, other};
  });
  const hits = results.flatMap(r => r.matches);
  assert.equal(hits.length, refs.length);
  return {registry_version:manifest.registry_version, old_gt:0, new_gt:new Set(hits.map(r => r.gt)).size,
    matched_entries:hits.length, results};
}

const result = replay();
if (process.argv[2] === '--json') process.stdout.write(JSON.stringify(result, null, 2) + '\n');
else {
  assert.deepEqual(result, JSON.parse(read('results.json')));
  console.log('已复核 %d 项 GT、%d 个入口的写入和付款证据。', result.new_gt, result.matched_entries);
}
