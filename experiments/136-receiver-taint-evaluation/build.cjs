'use strict';

const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {gzipSync} = require('node:zlib');
const {build} = require('../134-receiver-decider-apply/build.cjs');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const inventory = require('../119-source-authorization-workload/inventory.json');
const {queues_by_project} = require('../134-receiver-decider-apply/results.json');
const groups = queues_by_project.filter(group => group.queued.length);

if (process.argv[2] === undefined) {
  const packets = groups.flatMap((_, index) => JSON.parse(execFileSync(process.execPath,
    [__filename, String(index)], {encoding: 'utf8', maxBuffer: 32 * 1024 * 1024})));
  assert.equal(new Set(packets.map(packet => packet.id)).size, 32);
  process.stdout.write(gzipSync(JSON.stringify(packets) + '\n'));
} else {
  const group = groups[Number(process.argv[2])];
  const project = inventory.projects.find(row => row.project_id === group.project_id);
  const result = build(group.project_id, loadSources(project));
  assert.equal(result.decider.mode, 'apply');
  assert.deepEqual(result.packets.map(p => p.id), group.queued);
  console.log(JSON.stringify(result.packets));
}
