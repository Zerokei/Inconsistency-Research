"use strict";
// Offline adjudication of actual answers. The runner never imports this file.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const read = name => JSON.parse(fs.readFileSync(path.join(__dirname, name)));
const reference = read("../110-init-review-principles/finding-rescore-r231.json");
const matrix = read("matrix.json");
const reviews = read("claim-review.json");
const roots = [...reference.finding_matches, ...reference.false_negatives].map(r=>({
  case_id:r.case_id, finding_id:r.finding_id, indices:r.task_indices || [], hits:[]
}));
assert.equal(roots.length,51);
const noise = new Map();
const seen = new Set();
for(const packet of matrix){
  for(const [pos,decision] of packet.decisions.entries()){
    if(decision.source!=="established" || decision.creation_window==="closed_by_creation") continue;
    const key=packet.indices[0]+"/"+pos;
    seen.add(key);
    const label=reviews[key];
    assert(label, "Missing adjudication "+key);
    assert.equal(label.sha256, crypto.createHash("sha256").update(JSON.stringify(decision)).digest("hex"));
    assert(label.reason);
    if(label.index==="duplicate") continue;
    if(label.fp){
      const group = packet.project+"/"+label.fp;
      if(!noise.has(group)) noise.set(group,[]);
      noise.get(group).push(key);
    } else{
      const matches=roots.filter(r=>label.index==="close" ? r.finding_id==="AC-INIT-CONFIG-CLOSE-01" : r.indices.includes(label.index));
      assert(matches.length>0,key);
      for(const finding of matches) finding.hits.push(key);
    }
  }
}
assert.deepEqual([...seen].sort(),Object.keys(reviews).sort());
const tp=roots.filter(r=>r.hits.length).length, fp=noise.size, fn=roots.length-tp;
const statuses={}, source={}, usage={input_tokens:0,output_tokens:0,total_tokens:0};
for(const packet of matrix){
  statuses[packet.status]=(statuses[packet.status]||0)+1;
  for(const d of packet.decisions)source[d.source]=(source[d.source]||0)+1;
  for(const k of Object.keys(usage))usage[k]+=packet.usage?.[k] || 0;
}
const result={registry_version:231,tp,fp,fn,precision:tp/(tp+fp),recall:tp/roots.length,statuses,source,usage,
  unaddressed_entries_in_valid_packets:matrix.reduce((n,p)=>n+p.missing_entry_ids.length,0),findings:roots,unmatched:Object.fromEntries(noise)};
const bytes=JSON.stringify(result,null,2)+"\n", file=path.join(__dirname,"scores.json");
if(process.argv.includes("--save")&&!fs.existsSync(file))fs.writeFileSync(file,bytes,{flag:"wx"});
else assert.equal(fs.readFileSync(file,"utf8"),bytes);
console.log({tp,fp,fn,statuses,source,usage});
