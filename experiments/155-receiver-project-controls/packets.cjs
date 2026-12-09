'use strict';
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const {execFileSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {build} = require('../149-receiver-declaration-evidence/build.cjs');
const inventory = require('../119-source-authorization-workload/inventory.json').projects;
const groups = require('../134-receiver-decider-apply/results.json').queues_by_project;
const projects = new Map(inventory.map(p => [p.project_id, p]));
const families = p => p.historical_projects.map(n => n.toLowerCase().replace(/\s*·\s*\d{4}-\d{2}$/, ''));
const training = inventory.filter(p => p.development || groups.some(g => g.project_id === p.project_id && g.queued.length));
const names = new Set(training.flatMap(families));
const sourceHashes = new Set(training.flatMap(p => p.source_files.map(s => s.sha256)));
const eligible = groups.filter(g => {
  const p = projects.get(g.project_id);
  return !g.queued.length && g.deferred.length && !families(p).some(n => names.has(n)) &&
    !p.source_files.some(s => sourceHashes.has(s.sha256));
});
function rank(task) {
  return createHash('sha256').update('receiver-project-controls-v1\n' + task).digest('hex');
}
if (process.argv[2] === 'one') {
  const id = process.argv[3];
  const p = projects.get(id);
  const g = eligible.find(row => row.project_id === id);
  if (!g) throw Error('Invalid validation project');
  const task = [...g.deferred].sort((a,b) => rank(a).localeCompare(rank(b)))[0];
  const shadow = build(id, loadSources(p), {mode: 'shadow'}).packets;
  const selected = shadow.find(row => row.id === task);
  if (!selected) throw Error('Unreproducible pre-gate packet');
  process.stdout.write(JSON.stringify({project:id,packet:selected}));
} else {
  const rows = eligible.map(g => JSON.parse(execFileSync(process.execPath,[__filename,'one',g.project_id],{maxBuffer:32*1024*1024})));
  const dest=path.join(__dirname,'packets.json.gz');
  if (process.argv[2]==='verify') {
    require('node:assert/strict').deepEqual(JSON.parse(zlib.gunzipSync(fs.readFileSync(dest))),rows);
  } else {
    fs.writeFileSync(dest,zlib.gzipSync(JSON.stringify(rows)),{flag:'wx'});
  }
  console.log(rows.map(r => [r.project,r.packet.id]));
}
