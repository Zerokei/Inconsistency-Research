'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {execFileSync} = require('node:child_process');
const {gunzipSync} = require('node:zlib');
const read = name => fs.readFileSync(path.resolve(__dirname,name));
const json = name => JSON.parse(read(name));
const zipped = name => JSON.parse(gunzipSync(read(name)));
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const old = '../135-always-passing-auth/';
const frozenScore = json(old+'score.json');
assert.deepEqual(JSON.parse(execFileSync(process.execPath,[path.join(__dirname,old,'evaluate.cjs')])),frozenScore);
const cfg = json('manifest.json'), lock = json('lock.json');
for (const [name,hash] of Object.entries(lock.files)) assert.equal(sha(read(name)),hash,name);
assert.equal(sha(read(cfg.inventory)),cfg.inventory_sha256);
const registry = gunzipSync(read(cfg.registry_snapshot));
assert.equal(sha(registry),cfg.registry_sha256);
const inventory = json(cfg.inventory);
const bundles = zipped('candidates.json.gz'), oldBundles = zipped(old+'candidates.json.gz');
assert.deepEqual(bundles.map(r=>r.project),inventory.projects.map(p=>p.project_id));
const tasks = bundles.flatMap(r=>r.tasks), oldTasks = oldBundles.flatMap(r=>r.tasks);
const oldAnswers = new Map(json(old+'taint-results.json').map(r=>[r.task,r]));
const answers = json('taint-results.json');
assert.deepEqual(answers.map(r=>r.task),tasks.map(t=>t.key));
assert.equal(new Set(answers.map(r=>r.task)).size,tasks.length);
const reused = new Set(lock.reused), additions = tasks.filter(t=>!reused.has(t.key));
const removed = oldTasks.filter(t=>!tasks.some(u=>u.key===t.key));
const reviews = json('local-review.json');
assert.deepEqual(reviews.map(r=>r.task).sort(),additions.map(r=>r.key).sort());
const findings = json('../115-cross-contract-public-substep-scope/review.json').findings;
const dataset = JSON.parse(registry);
const observed = new Map();
for (const a of answers) {
  const receipt = (reused.has(a.task) ? old : '') + 'receipts/' + a.task + '-taint.json';
  const raw = json(receipt);
  assert.equal(raw.request_sha256,lock.requests[a.task]);
  if (reused.has(a.task)) assert.deepEqual(a,oldAnswers.get(a.task));
  if (a.status==='completed') assert.deepEqual(raw.answer,a.answer);
  observed.set(a.task,{verdict:a.answer?.verdict || a.status,receipt_sha256:sha(read(receipt))});
}
for (const oldTask of oldTasks.filter(t=>reused.has(t.key)))
  assert.deepEqual(oldTask.packet,tasks.find(t=>t.key===oldTask.key).packet);
const counts = {};
for (const r of bundles) for (const [k,n] of Object.entries(r.counts)) counts[k]=(counts[k]||0)+n;

function bySite(field) {
  const sites = new Map();
  for (const b of bundles) for (const s of b[field]) {
    const id = JSON.stringify([b.project,s.path,s.src,s.reason]);
    assert(!sites.has(id));
    sites.set(id,{project:b.project,...s});
  }
  return sites;
}
const v1Sites = bySite('baselineSites'), v2Sites = bySite('sites');
const siteDiff = (a,b) => [...a].filter(([key])=>!b.has(key)).map(([,s])=>s);
const addedSites = siteDiff(v2Sites,v1Sites), lostSites = siteDiff(v1Sites,v2Sites);
const reviewed = reviews.map(r=>{
  const task = additions.find(t=>t.key===r.task), o = task.origin;
  assert.equal(o.declaration,r.declaration);
  assert(o.lines.includes(r.line));
  const unit=read(path.resolve(__dirname,'../..',o.path));
  assert.equal(sha(unit),r.file_sha256);
  const primary = task.packet.source[0];
  assert.equal(primary.source.split('\n')[r.line-primary.lines[0]].trim(),unit.toString().split('\n')[r.line-1].trim());
  const cases=dataset.cases.filter(c=>c.source_files.some(s=>s.sha256===r.file_sha256)).map(c=>c.case_id);
  assert.deepEqual(cases,[r.case]);
  assert.deepEqual([...new Set(findings.filter(f=>cases.includes(f.case_id)).map(f=>f.mechanism_id))],r.case_mechanisms);
  return {...r,...observed.get(r.task)};
});
const byVerdict = {};
for (const {verdict} of observed.values()) byVerdict[verdict]=(byVerdict[verdict]||0)+1;
const targets=frozenScore.targets.map(t=>({case_id:t.case_id,finding:t.finding_id,mechanism:t.mechanism,
  retained_confirmations:t.matched_tasks.filter(id=>reused.has(id)&&observed.get(id).verdict==='confirmed')}));
const retained=targets.filter(t=>t.retained_confirmations.length).map(t=>t.mechanism);
const extraRoots=[...new Set(reviewed.filter(r=>r.verdict==='confirmed').flatMap(r=>r.matched))].filter(id=>!retained.includes(id));
console.log(JSON.stringify({
  registry_version:cfg.registry_version,bundles:bundles.length,inputs:bundles.reduce((s,r)=>s+r.files,0),
  v1_counts:frozenScore.counts,v2_counts:counts,added_sites:addedSites,lost_sites:lostSites,
  v1_encoded:frozenScore.counts.require+frozenScore.counts.ifRevert-frozenScore.counts.unsupported,
  v2_encoded:counts.require+counts.ifRevert-counts.unsupported,
  v1_queue:oldTasks.length,v2_queue:tasks.length,retained_requests:reused.size,added_requests:additions.length,
  removed_requests:removed.map(t=>t.key),v2_bundles_with_candidates:bundles.filter(r=>r.tasks.length).length,
  verdicts:byVerdict,added_review:reviewed,original_targets:targets,
  retained_gt:retained.length,new_confirmed_gt:extraRoots,new_gt_count:extraRoots.length
},null,2));
