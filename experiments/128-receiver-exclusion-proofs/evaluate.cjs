'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const routing=require('./routing.json');
const previous=require('../126-receiver-gate-triage/routing.json');
const cohort=require('../127-receiver-manual-audit/cohort.json');
const reviews=[1,2,3,4].flatMap(n=>require('../127-receiver-manual-audit/batch-'+n+'.json'));
const development=require('../120-source-authorization-address-relation/development-evaluation.json').findings;
const gt=new Set(development.map(x=>x.task_id));
const cases=new Map(reviews.map(r=>[r.id,r]));
const projects={},counts={},rules={},groups={};
const changed=[],incorrect=[];
assert.deepEqual(routing.map(r=>r.id),previous.map(r=>r.id));
assert.deepEqual(previous.filter(r=>r.lane==='review').map(r=>r.id),cohort.map(r=>r.id));
assert.deepEqual(reviews.map(r=>r.id),cohort.map(r=>r.id));
assert.equal(gt.size,11);
const zero=()=>({reviewed:0,newly_deferred:0});
for (const [i,r] of routing.entries()) {
  const before=previous[i];
  counts[r.lane]=(counts[r.lane]||0)+1;
  if (before.lane!=='review') {assert.deepEqual(r,before);continue;}
  const review=cases.get(r.id);
  const group=gt.has(r.id)?'development_gt':review.decision;
  const bucket=groups[group] ||= zero();
  const project=projects[r.project_id] ||= {primary_before:0,excludable:0,newly_deferred:0,primary_after:0};
  bucket.reviewed++;project.primary_before++;
  if (review.decision==='exclude') project.excludable++;
  if (r.lane==='review') {assert.deepEqual(r,before);project.primary_after++;continue;}
  assert.equal(r.lane,'defer');assert.equal(r.tier,'verified_receiver');
  assert.ok(r.proof.evidence.length);assert.equal(r.baseline_reason,before.reason);
  for(const s of [r.proof.entry||r.proof.check,...r.proof.evidence]) {
    const evidenceFile=path.resolve(__dirname,'../..',s.path);
    assert.ok(s.startLine>0 && s.endLine>=s.startLine);
    const lines=fs.readFileSync(evidenceFile,'utf8').split('\n');
    assert.ok(s.endLine<=lines.length && lines[s.startLine-1].trim());
  }
  bucket.newly_deferred++;project.newly_deferred++;
  rules[r.reason]=(rules[r.reason]||0)+1;
  changed.push(review.number);
  if (group!=='exclude') incorrect.push(review.number);
}
const eligible=reviews.filter(x=>x.decision==='exclude');
const byEvidence=Object.fromEntries(['explicit','scoped','none'].map(g=>{
  const items=eligible.filter(x=>x.gate===g);
  return [g,{eligible:items.length,newly_deferred:items.filter(x=>changed.includes(x.number)).length}];
}));
const uniqueProjects=Object.values(projects);
console.log(JSON.stringify({registry_version:235,baseline_primary:cohort.length,lanes:counts,manual_groups:groups,
  by_manual_evidence:byEvidence,by_rule:rules,changed_ordinals:changed,opposed_or_conditional_ordinals:incorrect,
  projects_with_reduction:uniqueProjects.filter(x=>x.newly_deferred).length,
  projects_with_eligible:uniqueProjects.filter(x=>x.excludable).length,projects},null,2));
