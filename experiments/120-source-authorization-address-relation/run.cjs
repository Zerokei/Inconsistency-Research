'use strict';
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {execFile} = require('node:child_process');
const {parseArgs,promisify} = require('node:util');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {detect} = require('../116-cross-contract-source-authorization/detector.cjs');
const {buildTasks} = require('../116-cross-contract-source-authorization/task-builder.cjs');
const {route} = require('../117-source-authorization-triage/route.cjs');
const {classify} = require('./triage.cjs');
const inventory = require('../119-source-authorization-workload/inventory.json');
const prior = require('../119-source-authorization-workload/results.json');
const baseline = new Map(prior.bundles.map(p => [p.project_id,p]));
const runFile = promisify(execFile);
const hash = data => crypto.createHash('sha256').update(data).digest('hex');

function measure(project, packetDir) {
  const reference = baseline.get(project.project_id);
  // This is a second-stage screen on exactly the 119 queue. Empty queues are
  // carried forward from that frozen run without parsing their sources again.
  if (!reference.review) return {project_id:project.project_id, items:[]};
  const sources = loadSources(project);
  const detection = detect(sources);
  const candidates = route(sources,detection.candidates).filter(d => d.lane === 'review').map(d => d.candidate);
  const classifications = classify(sources,candidates);
  // Build the baseline packets solely to verify identity against 119. Applying
  // classify before buildTasks lets callers assemble just the retained candidates.
  const packets = buildTasks(sources,{candidates},{scopeId:project.project_id});
  const digests = packets.map(p => ({id:p.id,sha256:hash(JSON.stringify(p)+'\n')}));
  assert.equal(packets.length,reference.review);
  assert.equal(hash(JSON.stringify(digests)),reference.packets_sha256,'119 packet digest mismatch');
  const items = classifications.map((result,i) => {
    const packet = packets[i];
    if (packetDir && result.retained)
      fs.writeFileSync(path.join(packetDir, packet.id+'.json'),JSON.stringify(packet)+'\n',{flag:'wx'});
    return {id:packet.id, ...result};
  });
  return {project_id:project.project_id,items};
}

async function main() {
  const {values} = parseArgs({options:{batch:{type:'string'},packets:{type:'string'}}});
  const active = inventory.projects.filter(p => baseline.get(p.project_id).review);
  const batchSize = 2;
  if (values.batch !== undefined) {
    const i = Number(values.batch);
    assert(Number.isInteger(i) && i >= 0);
    const rows = active.slice(i,i+batchSize).map(p => measure(p,values.packets));
    process.stdout.write(JSON.stringify(rows));
    return;
  }
  if (values.packets) fs.mkdirSync(values.packets);
  const done = new Map();
  for (let i=0; i<active.length; i+=batchSize*2) {
    const starts = [i,i+batchSize].filter(s=>s<active.length);
    const runs = await Promise.all(starts.map(s => {
      const args = [__filename,'--batch',String(s)];
      if (values.packets) args.push('--packets',values.packets);
      return runFile(process.execPath,args,{maxBuffer:32*1024*1024});
    }));
    for (const run of runs) for (const row of JSON.parse(run.stdout)) done.set(row.project_id,row);
    process.stderr.write('Measured '+done.size+'/'+active.length+' nonempty queues\n');
  }
  const projects = inventory.projects.map(p => done.get(p.project_id) ?? measure(p));
  assert.equal(projects.flatMap(p=>p.items).length,prior.all.review);
  process.stdout.write(JSON.stringify({registry_version:inventory.registry_version,projects})+'\n');
}
main().catch(error=>{console.error(error);process.exitCode=1;});
