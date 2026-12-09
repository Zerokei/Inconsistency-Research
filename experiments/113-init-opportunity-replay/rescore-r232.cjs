"use strict";
// Offline projection of reviewed claims onto the revised finding.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const root = path.resolve(__dirname, "../..");
const pins = {};
function read(name) {
  const bytes = fs.readFileSync(path.join(root, name));
  pins[name] = crypto.createHash("sha256").update(bytes).digest("hex");
  return JSON.parse(bytes);
}
const older = "experiments/110-init-review-principles/";
const newer = "experiments/113-init-opportunity-replay/";
const revision = "misc/dataset-workbench/evaluation-reference-revisions/20261123-behodler-config-phase-r3/";
const oldScore = read(older + "finding-rescore-r231.json");
const newScore = read(newer + "scores.json");
const oldRows = read(older + "v2/results.json");
const newRows = read(newer + "matrix.json");
const audit = read(newer + "claim-review.json");
const reference = read(revision + "reference.json");
const finding = reference.findings.find(f => f.id === "AC-INIT-CONFIG-CLOSE-01");
assert.equal(reference.revision, 3);
const role = name => finding.locations.find(x=>x.function === name && x.role !== "context").role;
assert.equal(role("endConfiguration()"), "root_cause");
assert.equal(role("setDAO(address)"), "affected_operation");
const gtKey = f => f.case_id + "/" + f.finding_id;
const gt = new Set([...oldScore.finding_matches, ...oldScore.false_negatives].map(gtKey));
assert.deepEqual(gt,new Set(newScore.findings.map(gtKey)));

function project(hits, noise, associatedGroups) {
  const kept = Object.keys(noise).filter(group => !associatedGroups.includes(group));
  for (const group of associatedGroups) assert(Object.hasOwn(noise,group));
  assert(hits.every(id=>gt.has(id)));
  const missing = [...gt].filter(id=>!hits.includes(id));
  const tp = new Set(hits).size, fp = kept.length, fn = missing.length;
  return {tp,fp,fn,precision:tp/(tp+fp),recall:tp/gt.size,missing,
    unmatched:Object.fromEntries(kept.map(k=>[k,noise[k]])),associatedGroups};
}
const beforeNoise = Object.fromEntries(oldScore.fp_groups.map(g=>[g.project+"/"+g.entry,g.tasks]));
const groups = new Set();
const reviewed = [];
for (const idx of [4,5]) {
  const old = oldRows[idx];
  const legacyGroup = beforeNoise["Behodler/Governable.setDAO"];
  assert(legacyGroup.includes(old.task) && old.final === "retain");
  reviewed.push({experiment:110,task:old.task,role:"standalone_unmatched",
    basis:"答复描述配置期可写 DAO，未指出普通主体能够决定何时关闭阶段。"});
  const row = newRows.find(r=>r.indices.includes(idx));
  const closure = row.decisions.find(d=>d.entry==="Governable.endConfiguration");
  const writer = row.decisions.find(d=>d.entry==="Governable.setDAO");
  for(const decision of [writer,closure]) {
    assert.equal(decision.source,"established");
    assert.notEqual(decision.creation_window,"closed_by_creation");
    const key = idx+"/"+row.decisions.indexOf(decision);
    assert.equal(audit[key].sha256,crypto.createHash("sha256").update(JSON.stringify(decision)).digest("hex"));
  }
  const writerKey=idx+"/"+row.decisions.indexOf(writer), rootKey=idx+"/"+row.decisions.indexOf(closure);
  const group=row.project+"/"+audit[writerKey].fp;
  assert(newScore.unmatched[group].includes(writerKey));
  assert(newScore.findings.find(f=>f.finding_id===finding.id).hits.includes(rootKey));
  groups.add(group);
  reviewed.push({experiment:113,packet:row.id,root:rootKey,associated:writerKey,
    basis:"同一实例与阶段的答复已指出普通主体可关闭配置期，DAO 改写解释该转换影响的后续写入资格。"});
}
const result = {registry_version:232,reference_revision:3,findings:gt.size,reviewed,
  runs:{experiment110v2:project(oldScore.finding_matches.map(gtKey),beforeNoise,[]),
  experiment113:project(newScore.findings.filter(f=>f.hits.length).map(gtKey),newScore.unmatched,[...groups])},sha256:pins};
const bytes=JSON.stringify(result,null,2)+"\n";
const file=path.join(__dirname,"finding-rescore-r232.json");
if(process.argv.includes("--save") && !fs.existsSync(file)) fs.writeFileSync(file,bytes,{flag:"wx"});
else assert.equal(fs.readFileSync(file,"utf8"),bytes);
for(const [name,{tp,fp,fn,precision,recall}] of Object.entries(result.runs)) console.log(name,{tp,fp,fn,precision,recall});
