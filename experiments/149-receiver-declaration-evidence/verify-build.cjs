'use strict';

const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const {gunzipSync} = require('node:zlib');
const {build} = require('./build.cjs');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const inventory = require('../119-source-authorization-workload/inventory.json');
const groups = require('../134-receiver-decider-apply/results.json').queues_by_project.filter(g => g.queued.length);

if (process.argv[2]) {
  const id = process.argv[2];
  const project = inventory.projects.find(p => p.project_id === id);
  const group = groups.find(g => g.project_id === id);
  const archive = JSON.parse(gunzipSync(fs.readFileSync(path.join(__dirname, 'packets.json.gz'))));
  const byId = new Map(archive.map(p => [p.id, p]));
  const rebuilt = build(id, loadSources(project));
  assert.equal(rebuilt.decider.mode, 'apply');
  assert.deepEqual(rebuilt.packets, group.queued.map(key => byId.get(key)));
} else {
  for (const group of groups) execFileSync(process.execPath, [__filename, group.project_id]);
  console.log('Verified', groups.length, 'projects and', groups.flatMap(g => g.queued).length, 'queued packets');
}
