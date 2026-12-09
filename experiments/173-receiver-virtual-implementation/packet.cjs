'use strict';
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const assert = require('node:assert/strict');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const inventory = require('../119-source-authorization-workload/inventory.json');
const queue = require('../134-receiver-decider-apply/results.json');
const {build, enrich} = require('./build.cjs');

const pilot = 'xcc116-ace4cd23f5e2fa40acf8f025';
const action = process.argv[2];
const original = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(__dirname,
  '../136-receiver-taint-evaluation/packets.json.gz')))).find(p => p.id === pilot);
const group = queue.queues_by_project.find(g => g.queued.includes(pilot));
const sources = loadSources(inventory.projects.find(p => p.project_id === group.project_id));
const output = build(group.project_id, sources);
assert.deepEqual(output.packets.map(p => p.id), group.queued);
const packet = output.packets.find(p => p.id === pilot);
assert.deepEqual(packet, enrich([original], sources)[0]);
assert.deepEqual(packet.evidence.slice(0, original.evidence.length), original.evidence);
assert.ok(packet.evidence.length > original.evidence.length && !packet.coverage.incomplete);
const file = path.join(__dirname, 'packet.json');
if (action === 'freeze') fs.writeFileSync(file, JSON.stringify(packet) + '\n', {flag: 'wx'});
else if (action === 'verify') assert.deepEqual(packet, JSON.parse(fs.readFileSync(file)));
else throw Error('Expected freeze or verify');
console.log(JSON.stringify({before: original.coverage.evidenceItems, after: packet.coverage.evidenceItems,
  chars_before: original.coverage.evidenceChars, chars_after: packet.coverage.evidenceChars,
  new_roles: packet.evidence.slice(original.evidence.length).map(e => e.roles)}));
