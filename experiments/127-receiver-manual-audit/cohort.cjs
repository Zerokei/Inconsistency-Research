'use strict';
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const fs=require('node:fs');
const path=require('node:path');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const inventory=require('../119-source-authorization-workload/inventory.json');
const inputs=require('../121-receiver-storage-profile/inputs.json');
const selected=require('../126-receiver-gate-triage/routing.json').filter(r=>r.lane==='review');
const rows=selected.map((r,i)=>{
  const source=inputs.find(s=>s.id===r.id);
  const packet=fs.readFileSync(path.join(process.argv[2],r.id+'.json'));
  assert.equal(sha(packet),source.packet_sha256);
  const p=JSON.parse(packet);
  const files=inventory.projects.find(x=>x.project_id===r.project_id).source_files.map(s=>s.path).sort();
  function loc(span) {return {path:files[Number(span.path.match(/\d+/)[0])-1],line:span.startLine,end:span.endLine};}
  assert.equal(r.id,p.id);
  return {number:i+1,id:r.id,project:r.project_id,receiver:r.receiver,signature:r.signature,
    entry:loc(p.entry),packet_sha256:source.packet_sha256,
    edges:p.edges.map(e=>({caller:e.caller,signature:e.signature,site:loc(e.site),resolution:e.resolution}))};
});
assert.equal(rows.length,112);
assert.equal(new Set(rows.map(r=>r.id)).size,112);
console.log(JSON.stringify(rows,null,2));
