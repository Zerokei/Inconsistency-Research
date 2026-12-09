'use strict';

const assert = require('node:assert/strict');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {build} = require('./build.cjs');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const inventory = require('../119-source-authorization-workload/inventory.json');
const routing = require('../128-receiver-exclusion-proofs/routing.json');
const answers = require('../133-receiver-evidence-sufficiency/decisions.json');
const findings = require('../120-source-authorization-address-relation/development-evaluation.json').findings;
const byId = new Map(answers.map(row => [row.task_id, row]));
const projects = inventory.projects.filter(p => routing.some(r => r.project_id === p.project_id));

function verifyProject(project) {
  const run = build(project.project_id, loadSources(project));
  assert.equal(run.decider.mode, 'apply');
  const expected = routing.filter(r => r.project_id === project.project_id && r.lane === 'review')
    .map(r => byId.get(r.id));
  assert.deepEqual(run.decider.decisions.map(r => [r.task_id, r.request_sha256, r.status, r.choice]),
    expected.map(r => [r.task_id, r.request_sha256, 'answered', r.choice]));
  const queued = run.packets.map(p => p.id);
  const deferred = run.decider.deferredPackets.map(p => p.id);
  assert.deepEqual(queued, expected.filter(r => r.route === 'taint').map(r => r.task_id));
  assert.deepEqual(deferred, expected.filter(r => r.route === 'defer').map(r => r.task_id));
  const requestBuilder = path.resolve(__dirname, '../119-source-authorization-workload/verify_packets.py');
  const prepared = execFileSync('uv', ['run', '--offline', 'python', requestBuilder], {
    input: run.packets.map(p => JSON.stringify(p) + '\n').join(''), encoding: 'utf8',
  });
  assert.equal(JSON.parse(prepared).count, queued.length);
  return {project_id: project.project_id, queued, deferred};
}

function verifyAll() {
  const groups = projects.map((_, index) => JSON.parse(execFileSync(process.execPath,
    [__filename, String(index)], {encoding: 'utf8'})));
  const queued = groups.flatMap(group => group.queued);
  const deferred = groups.flatMap(group => group.deferred);
  assert.deepEqual([...queued, ...deferred].sort(), [...byId.keys()].sort());
  assert.equal(queued.length, 32);
  assert.equal(deferred.length, 55);
  assert.equal(new Set(findings.map(f => f.task_id)).size, 11);
  const gt = findings.map(({case_id, finding_id, task_id, project_id}) => {
    assert.ok(groups.find(g => g.project_id === project_id).queued.includes(task_id), case_id);
    return {case_id, finding_id, task_id};
  });
  return {registry_version: 235, projects: groups.length, primary: queued.length + deferred.length,
    taint_requests_prepared: queued.length, deferred: deferred.length, development_gt_in_taint: gt,
    queues_by_project: groups};
}

const index = process.argv[2];
const report = index === undefined ? verifyAll() : verifyProject(projects[Number(index)]);
if (index !== undefined) console.error(`[${Number(index) + 1}/${projects.length}] ${report.project_id}`);
console.log(JSON.stringify(report, null, 2));
