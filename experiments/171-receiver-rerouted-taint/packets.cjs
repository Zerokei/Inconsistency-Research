'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {gzipSync, gunzipSync} = require('node:zlib');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {build} = require('../149-receiver-declaration-evidence/build.cjs');
const {projects} = require('../119-source-authorization-workload/inventory.json');
const {queues_by_project: groups} = require('../134-receiver-decider-apply/results.json');
const archived = require('../133-receiver-evidence-sufficiency/decisions.json');
const {extra_tasks: tasks} = require('../170-receiver-decider-confidence/results.json').find(r => r.min_defer_confidence === 0.5);
const selected = groups.filter(g => g.deferred.some(id => tasks.includes(id)));
const destination = path.join(__dirname, 'packets.json.gz');

if (process.argv[2] === 'project') {
  const group = selected.find(g => g.project_id === process.argv[3]);
  const project = projects.find(p => p.project_id === group.project_id);
  const modelInput = build(project.project_id, loadSources(project), {mode: 'shadow', live: false});
  const rows = group.deferred.filter(id => tasks.includes(id)).map(id => {
    const decision = modelInput.decider.decisions.find(r => r.task_id === id);
    const original = archived.find(r => r.task_id === id);
    assert.equal(decision.route, 'defer');
    assert.equal(decision.request_sha256, original.request_sha256);
    const packet = modelInput.packets.find(p => p.id === id);
    assert.ok(packet && !packet.coverage.incomplete && !packet.coverage.truncated);
    return {project: project.project_id, packet};
  });
  process.stdout.write(JSON.stringify(rows));
} else {
  const rows = selected.flatMap(g => JSON.parse(execFileSync(process.execPath, [__filename, 'project', g.project_id],
    {maxBuffer: 32 * 1024 * 1024}))).sort((a,b) => a.packet.id.localeCompare(b.packet.id));
  assert.deepEqual(rows.map(r => r.packet.id), tasks);
  if (process.argv[2] === 'freeze') {
    fs.writeFileSync(destination, gzipSync(JSON.stringify(rows)), {flag:'wx'});
  } else if (process.argv[2] === 'verify') {
    assert.deepEqual(rows, JSON.parse(gunzipSync(fs.readFileSync(destination))));
  } else throw new Error('Use freeze or verify');
  console.log(rows.length, 'frozen packets across', selected.length, 'projects');
}
