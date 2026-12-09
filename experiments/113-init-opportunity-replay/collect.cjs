"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {validateAnswer} = require("../112-init-opportunity-review/review.cjs");
const read = file => JSON.parse(fs.readFileSync(path.join(__dirname,file)));
const pins = read("manifest.json");
const baseline = read("../110-init-review-principles/v2/matrix.json");
const rows = new Map(baseline.map(x=>[x.task,x]));
const sites = read("../99-initialization-audit/syntax-fix/entries.json").flatMap(e=>e.instances.map(s=>({...s,project:e.project})));
const site = new Map(sites.map(x=>[x.taskKey,x]));
const packets = read("packets.json");
const matrix = [];
for(const {input:p} of packets) {
  const id = p.opportunity_id;
  const anchors = p.anchor_contexts.map(x=>rows.get(x.source_task));
  const first = anchors[0];
  const project = site.get(first.task).project;
  const filename = path.join(__dirname,"receipts",id+"-review.json");
  const receipt = fs.existsSync(filename) ? JSON.parse(fs.readFileSync(filename)) : {status:"pending"};
  if (receipt.request_sha256) assert.equal(receipt.request_sha256, pins.requests[id]);
  const row = {id,indices:anchors.map(a=>a.index),project,status:receipt.status,usage:receipt.response?.usage,
    missing_entry_ids:[],decisions:[]};
  if(receipt.status==="completed") {
    try {validateAnswer(p, receipt.answer);}
    catch(error){row.status="invalid";row.error=error.message;}
    if(row.status==="completed"){
      const declarations = new Map(p.declarations.map(d=>[d.id,d]));
      const decisions = receipt.answer.decisions;
      row.missing_entry_ids = p.entries.filter(e=>!decisions.some(d=>d.entry_id===e.id)).map(e=>e.id);
      row.decisions=decisions.map(d=>{
        const decl = declarations.get(d.entry_id);
        const entry=(decl.contract || p.storage_scope.declaration_contract)+"."+
          (decl.source.match(/\bfunction\s+([\w$]+)\s*\(/)?.[1] || decl.fn || decl.name || "?");
        return {...d,entry,line:decl.line};
      });
    }
  }
  matrix.push(row);
}
matrix.sort((a,b)=>a.indices[0]-b.indices[0]);
const counts = {};
for(const r of matrix) counts[r.status]=(counts[r.status]||0)+1;
if(process.argv.includes("--save")){
  assert(!counts.started && !counts.pending);
  const bytes=JSON.stringify(matrix,null,2)+"\n";
  const filename=path.join(__dirname,"matrix.json");
  if(fs.existsSync(filename)) assert.equal(fs.readFileSync(filename,"utf8"),bytes);
  else fs.writeFileSync(filename,bytes,{flag:"wx"});
}
console.log(counts);
if(process.argv.includes("--alarms"))for(const r of matrix) for(const d of r.decisions){
  if(d.source==="established")console.log(r.indices.join("+"),r.project,d.entry,d.creation_window,d.effect,d.authorization);
}
