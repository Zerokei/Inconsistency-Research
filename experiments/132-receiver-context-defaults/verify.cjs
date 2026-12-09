'use strict';

const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const path = require('node:path');
const {build} = require('./build.cjs');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const inventory = require('../119-source-authorization-workload/inventory.json');
const routing = require('../128-receiver-exclusion-proofs/routing.json');
const comparison = require('../131-receiver-context-budgets/results.json');
const development = require('../120-source-authorization-address-relation/development-evaluation.json').findings;
const reference = new Map(comparison.rows.map(row => [row.id, row.variants.combined]));
const projects = inventory.projects.filter(p => routing.some(r => r.project_id === p.project_id));

function verifyProject(project) {
  const expected = routing.filter(row => row.project_id === project.project_id);
  const run = build(project.project_id, loadSources(project), {includeSecondary: true});
  assert.deepEqual(run.decisions, expected.map(({id, receiver, signature, project_id, ...gate}) => gate));
  assert.equal(run.decider.mode, 'shadow');
  assert.deepEqual(run.decider.deferredPackets, []);
  const packets = [...run.packets, ...run.secondaryPackets];
  const requestCheck = path.resolve(__dirname, '../119-source-authorization-workload/verify_packets.py');
  const prepared = execFileSync('uv', ['run', '--offline', 'python', requestCheck], {
    input: packets.map(p => JSON.stringify(p) + '\n').join(''), encoding: 'utf8',
  });
  assert.equal(JSON.parse(prepared).count, packets.length);
  for (const [lane, group] of [['review', run.packets], ['secondary', run.secondaryPackets]]) {
    assert.deepEqual(group.map(p => p.id), expected.filter(r => r.lane === lane).map(r => r.id));
    for (const {coverage: c} of group) {
      assert.equal(c.limits.maxExcerptChars, 48_000);
      assert.equal(c.limits.maxEvidenceItems, 512);
      assert.equal(c.limits.maxAncestorsPerEdge, 32);
      assert.equal(c.limits.maxEvidenceChars, 48_000);
      assert.ok(c.evidenceChars <= c.limits.maxEvidenceChars);
    }
  }
  assert.equal(run.decider.decisions.length, run.packets.length);
  for (const [index, packet] of run.packets.entries()) {
    const decision = run.decider.decisions[index];
    const measured = reference.get(packet.id);
    assert.equal(decision.task_id, packet.id);
    assert.equal(decision.request_sha256, measured.request_sha256);
    assert.equal(packet.coverage.evidenceChars, measured.source_chars);
    assert.equal(packet.coverage.incomplete, false);
    assert.equal(packet.coverage.truncated, false);
  }
  return {
    primary: run.packets.map(p => p.id),
    secondary: run.secondaryPackets.length,
    secondary_complete: run.secondaryPackets.filter(p => !p.coverage.incomplete).length,
  };
}

function verifyAll() {
  // Each compiler instance can release its heap after its project completes.
  const results = projects.map((_, index) => JSON.parse(execFileSync(process.execPath,
    [__filename, String(index)], {encoding: 'utf8'})));
  const ids = results.flatMap(row => row.primary).sort();
  assert.deepEqual(ids, [...reference.keys()].sort());
  assert.ok(development.every(f => ids.includes(f.task_id)));
  return {
    projects: projects.length, primary_complete: ids.length, development_gt: development.length,
    secondary: results.reduce((sum, row) => sum + row.secondary, 0),
    secondary_complete: results.reduce((sum, row) => sum + row.secondary_complete, 0),
  };
}

const result = process.argv[2] === undefined ? verifyAll() : verifyProject(projects[Number(process.argv[2])]);
console.log(JSON.stringify(result, null, 2));
