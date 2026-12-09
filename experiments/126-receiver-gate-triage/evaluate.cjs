'use strict';
const assert=require('node:assert/strict');
const rows=require('./routing.json');
const previous=require('../124-receiver-caller-gate/routing.json');
const samples=require('../125-receiver-control-sample/results.json').rows;
const targets=require('../120-source-authorization-address-relation/development-evaluation.json').findings;
const profiles=require('../121-receiver-storage-profile/profiles.json');
assert.deepEqual(rows.map(r=>r.id),previous.map(r=>r.id));
assert.deepEqual(rows.map(r=>r.id),profiles.map(r=>r.id));
const byId=new Map(rows.map(r=>[r.id,r]));
const old=new Map(previous.map(r=>[r.id,r]));
const gtIds=new Set(targets.map(t=>t.task_id));
const sampleIds=new Set(samples.map(r=>r.id));
const devProjects=new Set(rows.filter(r=>gtIds.has(r.id)||sampleIds.has(r.id)).map(r=>r.project_id));
function count(group) {
  return {n:group.length, strict124_first:group.filter(r=>old.get(r.id).lane==='review').length,
    observed124_first:group.filter(r=>!old.get(r.id).authority).length,
    primary:group.filter(r=>r.lane==='review').length,
    secondary:group.filter(r=>r.lane==='secondary').length,
    verified_address:group.filter(r=>r.tier==='verified').length,
    verified_nonmember:group.filter(r=>r.tier==='verified_nonmember').length,
    observed:group.filter(r=>r.authority).length,
    possible_open:group.filter(r=>r.reason==='potential_public_authority_writer').length};
}
const priority=profiles.filter(({features:f})=>f.reachableAppends || f.reachableParameterValueScalarAssignments ||
    f.reachableParameterAddressKeyDecrements || f.reachableParameterAddressKeyZeroAssignments ||
    (!f.reachableStorageWrites && f.reachableExternalCalls)).map(r=>byId.get(r.id));
const result={all:count(rows),development_gt:count(rows.filter(r=>gtIds.has(r.id))),
  controls:count(samples.map(r=>byId.get(r.id))),
  manual_gated_controls:count(samples.filter(r=>r.explicit).map(r=>byId.get(r.id))),
  remaining_entries:count(rows.filter(r=>!gtIds.has(r.id)&&!sampleIds.has(r.id))),
  outside_development_projects:count(rows.filter(r=>!devProjects.has(r.project_id))),
  priority_121:count(priority),gt:targets.map(t=>({mechanism:t.mechanism_id,id:t.task_id,lane:byId.get(t.task_id).lane})),
  control_rows:samples.map(s=>({number:s.number,id:s.id,explicit:s.explicit,observed:!!byId.get(s.id).authority,tier:byId.get(s.id).tier}))};
console.log(JSON.stringify(result,null,2));
