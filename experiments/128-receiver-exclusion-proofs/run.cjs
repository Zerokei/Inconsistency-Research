'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {makeGate} = require('./gate.cjs');
const inputs = require('../121-receiver-storage-profile/inputs.json');
const projects = require('../119-source-authorization-workload/inventory.json').projects;
const active = projects.filter(p=>inputs.some(row=>row.project_id===p.project_id));

if (process.argv[2]==='--batch') {
  const start=Number(process.argv[3]);
  const rows=active.slice(start,start+3).flatMap(project=>{
    const classify=makeGate(parseSources(loadSources(project)).views);
    return inputs.filter(row=>row.project_id===project.project_id).map(row=>({
      id:row.id,project_id:row.project_id,receiver:row.receiver,signature:row.signature,...classify(row)
    }));
  });
  process.stdout.write(JSON.stringify(rows));
} else {
  const rows=[];
  for (let start=0;start<active.length;start+=3) {
    const batch=execFileSync(process.execPath,[__filename,'--batch',String(start)],{maxBuffer:8*1024*1024});
    rows.push(...JSON.parse(batch));
  }
  assert.deepEqual(rows.map(row=>row.id),inputs.map(row=>row.id));
  process.stdout.write(JSON.stringify(rows,null,2)+'\n');
}
