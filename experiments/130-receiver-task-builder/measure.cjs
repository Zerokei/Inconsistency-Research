'use strict';

const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const path = require('node:path');
const {build} = require('./build.cjs');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const inventory = require('../119-source-authorization-workload/inventory.json');
const routing = require('../128-receiver-exclusion-proofs/routing.json');
const baseline = require('../129-post-builder-decider/online-v1/decisions.json');
const gt = require('../120-source-authorization-address-relation/development-evaluation.json').findings;
const verifyPackets = path.resolve(__dirname, '../119-source-authorization-workload/verify_packets.py');
const projects = inventory.projects.filter(p => routing.some(row => row.project_id === p.project_id));

function remainingGaps(coverage) {
  const gaps = {};
  for (const name of ['edges', 'ancestors', 'dependencies']) {
    const missing = coverage[name].total - coverage[name].included;
    if (missing) gaps[name] = missing;
  }
  for (const name of ['partial', 'omitted', 'unavailable']) {
    if (coverage.locations[name]) gaps[name] = coverage.locations[name];
  }
  assert.equal(Object.keys(gaps).length > 0, coverage.incomplete);
  return gaps;
}

function measureProject(index) {
  const project = projects[index];
  const expected = routing.filter(row => row.project_id === project.project_id);
  const run = build(project.project_id, loadSources(project), {includeSecondary: true});
  assert.deepEqual(run.decisions, expected.map(({id, project_id, receiver, signature, ...rule}) => rule));
  assert.equal(run.decider.mode, 'shadow');
  assert.deepEqual(run.decider.deferredPackets, []);
  const packets = [...run.packets, ...run.secondaryPackets];
  const prepared = JSON.parse(execFileSync('uv', ['run', '--offline', 'python', verifyPackets], {
    input: packets.map(packet => JSON.stringify(packet) + '\n').join(''), encoding: 'utf8',
  }));
  assert.equal(prepared.count, packets.length);

  for (const [lane, group] of [['review', run.packets], ['secondary', run.secondaryPackets]]) {
    assert.deepEqual(group.map(p => p.id), expected.filter(r => r.lane === lane).map(r => r.id));
    for (const p of group) assert.equal(p.coverage.dependencies.included, p.coverage.dependencies.total);
  }
  const primary = run.packets.map((packet, index) => {
    const decision = run.decider.decisions[index];
    assert.equal(decision.task_id, packet.id);
    assert.match(decision.request_sha256, /^[a-f0-9]{64}$/);
    const c = packet.coverage;
    return {
      id: packet.id, receiver: packet.receiver, signature: packet.signature,
      packet_sha256: createHash('sha256').update(JSON.stringify(packet) + '\n').digest('hex'),
      decider_request_sha256: decision.request_sha256,
      dependencies: c.dependencies.included, evidence_items: c.evidenceItems,
      evidence_chars: c.evidenceChars, gaps: remainingGaps(c),
    };
  });
  return {primary, secondary: run.secondaryPackets.length};
}

function measureAll() {
  const primary = [];
  let secondary = 0;
  // Release the compiler heap between projects.
  for (const index of projects.keys()) {
    const result = JSON.parse(execFileSync(process.execPath, [__filename, String(index)], {encoding: 'utf8'}));
    primary.push(...result.primary);
    secondary += result.secondary;
  }
  primary.sort((a, b) => a.id.localeCompare(b.id));
  assert.deepEqual(primary.map(p => p.id), baseline.map(r => r.task_id));
  const ids = new Set(primary.map(p => p.id));
  assert.ok(gt.every(finding => ids.has(finding.task_id)));
  const complete = primary.filter(p => !Object.keys(p.gaps).length).length;
  return {registry_version: 235, primary_count: primary.length, secondary_count: secondary,
    development_gt_retained: gt.length, previously_complete: baseline.filter(r => r.packet_complete).length,
    complete, incomplete: primary.length - complete, primary};
}

const result = process.argv[2] === undefined ? measureAll() : measureProject(Number(process.argv[2]));
console.log(JSON.stringify(result, null, 2));
