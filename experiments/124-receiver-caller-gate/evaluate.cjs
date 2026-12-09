'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const hash=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const rows=require('./routing.json');
const inputs=require('../121-receiver-storage-profile/inputs.json');
const profiles=require('../121-receiver-storage-profile/profiles.json');
const targets=require('../120-source-authorization-address-relation/development-evaluation.json').findings;
const controls=fs.readFileSync(path.join(__dirname,'../../misc/planning/cross-contract-call-pairs-r235.md'),'utf8')
  .split('\n').filter(l=>/^\| N\d+ /.test(l)).map(l=>({control:l.match(/^\| (N\d+) /)[1],id:l.match(/`(xcc116-[a-z0-9]+)`/)[1]}));
assert.deepEqual(rows.map(r=>r.id),inputs.map(r=>r.id));
assert.deepEqual(rows.map(r=>r.id),profiles.map(r=>r.id));
assert.equal(controls.length,12);
const byId=new Map(rows.map(r=>[r.id,r]));
const histogram={};
for(const r of rows) histogram[r.reason]=(histogram[r.reason]||0)+1;
const ranked=profiles.filter(({features:f}) => f.reachableAppends || f.reachableParameterValueScalarAssignments ||
  f.reachableParameterAddressKeyDecrements || f.reachableParameterAddressKeyZeroAssignments ||
  (f.reachableStorageWrites===0 && f.reachableExternalCalls>0));
const review=r=>r.lane==='review';
const results={
  registry_version:235,baseline:rows.length,recognized_gates:rows.filter(r=>r.authority).length,
  review:rows.filter(review).length,deferred:rows.filter(r=>!review(r)).length,reasons:histogram,
  gt:targets.map(t=>({id:t.task_id,mechanism:t.mechanism_id,lane:byId.get(t.task_id).lane})),
  controls:controls.map(c=>({...c,reason:byId.get(c.id).reason,lane:byId.get(c.id).lane})),
  ranked_121_before:ranked.length,ranked_121_after:ranked.filter(r=>review(byId.get(r.id))).length,
  retained_packets_sha256:hash(JSON.stringify(inputs.filter(i=>review(byId.get(i.id))).map(i=>[i.id,i.packet_sha256])))
};
process.stdout.write(JSON.stringify(results,null,2)+'\n');
