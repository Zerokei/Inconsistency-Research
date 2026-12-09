'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {gunzipSync} = require('node:zlib');
const {execFileSync} = require('node:child_process');
const assert = require('node:assert/strict');
const {buildCertificates} = require('./partition.cjs');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const inventory = require('../119-source-authorization-workload/inventory.json').projects;
const groups = require('../134-receiver-decider-apply/results.json').queues_by_project;
const archive = name => JSON.parse(gunzipSync(fs.readFileSync(path.join(__dirname,name,'packets.json.gz'))));
const packets = new Map(archive('../149-receiver-declaration-evidence').map(p => [p.id,p]));
const controls = archive('../155-receiver-project-controls');
const projects = new Map(groups.filter(g => g.queued.length).map(g => [g.project_id,g.queued.map(id => packets.get(id))]));
for (const {project,packet} of controls) {
  assert(!projects.has(project));
  projects.set(project,[packet]);
}
if (process.argv[2] === 'one') {
  const id = process.argv[3];
  const source = loadSources(inventory.find(p => p.project_id === id));
  process.stdout.write(JSON.stringify(buildCertificates(source,projects.get(id))));
} else {
  const rows = [...projects.keys()].flatMap(id => JSON.parse(execFileSync(process.execPath,
    [__filename,'one',id],{maxBuffer:32*1024*1024})));
  assert.equal(new Set(rows.map(r => r.task)).size,packets.size + controls.length);
  if (process.argv[2] === 'verify') {
    assert.deepEqual(rows,require('./certificates.json'));
    console.log('Rebuilt',rows.length,'source checks');
  } else if (process.argv[2] === 'build') {
    fs.writeFileSync(path.join(__dirname,'certificates.json'),JSON.stringify(rows,null,2)+'\n',{flag:'wx'});
    console.log(rows.length,'entries;',rows.filter(r => r.certificate).length,'with a certificate');
  } else throw Error('Use build or verify');
}
