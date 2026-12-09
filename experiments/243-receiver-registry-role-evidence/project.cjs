'use strict';
const {gunzipSync}=require('node:zlib');
const fs=require('node:fs'),path=require('node:path');
const assert=require('node:assert/strict');
const inv=require('../119-source-authorization-workload/inventory.json');
const {loadSources}=require('../116-cross-contract-source-authorization/build.cjs');
const {build,analyze}=require('./build.cjs');
const prev=JSON.parse(gunzipSync(fs.readFileSync(path.resolve(__dirname,'../..',inv.registry_snapshot))));
const current=JSON.parse(gunzipSync(fs.readFileSync(path.resolve(__dirname,'../242-receiver-interface-copies/registry-252.json.gz'))));
const cases=reg=>new Map(reg.cases.filter(c=>c.status==='classified').map(c=>[c.case_id,c.source_files]));
const old=cases(prev), now=cases(current);
assert.deepEqual([...old.keys()].sort(),[...now.keys()].sort());
const [id,receiver,signature]=process.argv.slice(2);
const project=inv.projects.find(p=>p.project_id===id);
const source_files=[...project.source_files];
for (const caseId of project.case_ids) {
  for (const f of old.get(caseId)) assert.deepEqual(now.get(caseId).find(n=>n.path===f.path),f);
  for (const f of now.get(caseId)) {
    if (old.get(caseId).some(o=>o.path===f.path) || ['public-reproduction','reconstructed'].includes(f.source_provenance)) continue;
    if (!source_files.some(s=>s.sha256===f.sha256 && JSON.stringify(s.target_scope)===JSON.stringify(f.target_scope??null)))
      source_files.push({path:f.path,sha256:f.sha256,target_scope:f.target_scope??null});
  }
}
const s=loadSources({...project,source_files});
if (receiver) {
  const result=build(id,s);
  const row=result.rows.find(r=>r.candidate.receiver===receiver && r.candidate.signature===signature);
  const packet=result.packets.find(p=>p.receiver===receiver && p.signature===signature);
  console.log(JSON.stringify({stage:row?.stage??'absent',packet:packet??null}));
} else {
  const {baseline,rows}=analyze(s);
  const key=c=>[c.receiver,c.signature,c.entry.path,c.entry.start];
  const primary=rs=>rs.filter(r=>r.stage==='review').map(r=>key(r.candidate));
  const oldPrimary=primary(baseline),newPrimary=primary(rows);
  const missing=(left,right)=>left.filter(e=>!right.some(x=>JSON.stringify(x)===JSON.stringify(e)));
  console.log(JSON.stringify({id,raw:baseline.length, before:oldPrimary.length,after:newPrimary.length,
    added:missing(newPrimary,oldPrimary),removed:missing(oldPrimary,newPrimary),
    enriched:rows.filter((r,i)=>r.stage==='review' && r.candidate!==baseline[i].candidate).map(r=>key(r.candidate))}));
}
