'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {detect} = require('../116-cross-contract-source-authorization/detector.cjs');
const {buildTasks} = require('../116-cross-contract-source-authorization/task-builder.cjs');
const inventory = require('../119-source-authorization-workload/inventory.json');
const routing = require('../128-receiver-exclusion-proofs/routing.json');
const reference = require('../131-receiver-context-budgets/results.json');
const hashes = new Map(reference.rows.map(r => [r.id, r.variants.combined.request_sha256]));
const primary = routing.filter(row => row.lane === 'review');
const projects = inventory.projects.filter(p => primary.some(r => r.project_id === p.project_id));
const [, , directory, index] = process.argv;
if (!directory) throw Error('Pass an empty output directory');
if (index === undefined) {
  assert.deepEqual(fs.readdirSync(directory), []);
  for (const i of projects.keys()) execFileSync(process.execPath, [__filename, directory, String(i)]);
  assert.deepEqual(fs.readdirSync(directory).sort(), [...hashes.keys()].sort().map(id => id + '.json'));
} else {
  const project = projects[Number(index)];
  const expected = primary.filter(r => r.project_id === project.project_id);
  const sources = loadSources(project);
  const candidates = detect(sources).candidates.filter(c =>
    expected.some(r => r.receiver === c.receiver && r.signature === c.signature));
  // Membership is frozen. run.py separately verifies all 87 request hashes
  // against the ones confirmed through the normal experiment-132 entry point.
  const packets = buildTasks(sources, {candidates}, {
    scopeId: project.project_id, maxDependencies: Number.MAX_SAFE_INTEGER, ...reference.budgets.combined,
  }).filter(p => expected.some(r => r.id === p.id));
  assert.deepEqual(packets.map(p => p.id), expected.map(r => r.id));
  for (const packet of packets) {
    assert.equal(packet.coverage.incomplete, false);
    fs.writeFileSync(path.join(directory, packet.id + '.json'), JSON.stringify(packet) + '\n', {flag: 'wx'});
  }
}
