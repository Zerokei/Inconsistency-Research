'use strict';
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const sha = data => crypto.createHash('sha256').update(data).digest('hex');
const seed = sha(fs.readFileSync(path.join(__dirname, '../../datasets/manifest.json')));
assert.equal(seed, require('../121-receiver-storage-profile/manifest.json').registry_sha256);
const entries = require('../121-receiver-storage-profile/inputs.json');
const targets = new Set(require('../120-source-authorization-address-relation/development-evaluation.json')
  .findings.map(row => row.task_id));
const population = entries.filter(row => !targets.has(row.id));
assert.equal(population.length, 156);
assert.equal(new Set(population.map(row => row.id)).size, 156);
function order(a,b) { return a.rank < b.rank ? -1 : a.rank > b.rank ? 1 : 0; }
const sample = population.map(row => ({row, rank:sha(seed+'\n'+row.id)})).sort(order).slice(0,24);
const projects = require('../119-source-authorization-workload/inventory.json').projects;
const draws = sample.map(({row,rank},i) => {
  const raw = fs.readFileSync(path.join(process.argv[2],row.id+'.json'));
  assert.equal(sha(raw),row.packet_sha256);
  const packet = JSON.parse(raw);
  const files = projects.find(p => p.project_id===row.project_id).source_files.map(s=>s.path).sort();
  const location = s => ({path:files[Number(s.path.match(/\d+/)[0])-1],line:s.startLine,end:s.endLine});
  // One display edge per sampled receiver, uniformly ranked independently of its behavior.
  const {edge} = packet.edges.map((edge,j) => ({edge,rank:sha(seed+'\n'+row.id+'\nedge\n'+j)})).sort(order)[0];
  assert.equal(packet.id,row.id);
  assert.equal(location(packet.entry).path,row.entry.path);
  return {number:i+1,rank,id:row.id,project:row.project_id,receiver:row.receiver,signature:row.signature,
    packet_sha256:row.packet_sha256,caller:edge.caller,callerSignature:edge.signature,
    call:location(edge.site),entry:location(packet.entry),resolution:edge.resolution,edgeCount:packet.edges.length};
});
process.stdout.write(JSON.stringify(draws,null,2)+'\n');
