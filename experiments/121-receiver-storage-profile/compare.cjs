'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {findings} = require('../120-source-authorization-address-relation/development-evaluation.json');
const inputs = require('./inputs.json');
const labels = new Map(findings.map(f=>[f.task_id,f.mechanism_id]));
const devProjects = new Set(findings.map(f=>f.project_id));

function compare(rows) {
  assert.deepEqual(rows.map(r=>r.id),inputs.map(i=>i.id));
  const targets = rows.filter(r=>labels.has(r.id)), others = rows.filter(r=>!labels.has(r.id));
  assert.equal(targets.length,11);
  assert.equal(others.length,156);
  const otherDev = others.filter(r=>devProjects.has(r.project_id));
  const nonGfa = targets.filter(r=>r.project_id!=='gfa');
  const nonGfaOthers = others.filter(r=>r.project_id!=='gfa');
  const columns = Object.keys(rows[0].features).filter(k=>
    typeof rows[0].features[k] === 'boolean' || typeof rows[0].features[k] === 'number');
  const rules = new Map(columns.map(k=>[k, f=>Boolean(f[k])]));
  for (const prefix of ['direct','reachable']) {
    for (const suffix of ['StorageWrites','DistinctStorageRoots']) {
      const name=prefix+suffix;
      if (columns.includes(name)) rules.set(name+'AtLeastTwo',f=>f[name]>=2);
    }
  }
  if (columns.includes('reachableSenderKeyWrites') && columns.includes('reachableStorageWrites'))
    rules.set('observedWriteWithoutObservedSenderKey',f=>f.reachableStorageWrites>0 && !f.reachableSenderKeyWrites);
  if (columns.includes('reachableParameterValueScalarAssignments')) {
    rules.set('parameterKeyOrScalarValue',f=>Boolean(f.reachableParameterKeyWrites ||
      f.reachableParameterValueScalarAssignments));
    if (columns.includes('reachableParameterAddressKeyWrites')) {
      rules.set('addressParameterKeyOrScalarValue',f=>Boolean(f.reachableParameterAddressKeyWrites ||
        f.reachableParameterValueScalarAssignments));
    }
  }
  if (columns.includes('reachableParameterAddressKeyZeroAssignments') &&
      columns.includes('reachableParameterAddressKeyDecrements')) {
    const selectedWrites = f =>
      f.reachableAppends > 0 || f.reachableParameterValueScalarAssignments > 0 ||
      f.reachableParameterAddressKeyDecrements > 0 || f.reachableParameterAddressKeyZeroAssignments > 0;
    const externalOnly = f => f.reachableStorageWrites === 0 && f.reachableExternalCalls > 0;
    rules.set('appendOrParameterScalarOrAddressKeyDebitOrZero', selectedWrites);
    rules.set('observedExternalCallWithoutObservedLocalWrite', externalOnly);
    rules.set('selectedWritesOrExternalCallWithoutObservedLocalWrite', f => selectedWrites(f) || externalOnly(f));
  }
  const distribution = {};
  for (const [k,test] of rules) {
    const matches = group=>group.filter(r=>test(r.features));
    distribution[k] = {targets:matches(targets).length, others:matches(others).length,
      matched_targets:matches(targets).map(r=>labels.get(r.id)).sort((a,b)=>a-b),
      others_in_development_projects:matches(otherDev).length,
      targets_outside_gfa:matches(nonGfa).length, others_outside_gfa:matches(nonGfaOthers).length};
  }
  return {denominators:{targets:targets.length,others:others.length,
    others_in_development_projects:otherDev.length,targets_outside_gfa:nonGfa.length,
    others_outside_gfa:nonGfaOthers.length},distribution};
}
const rows = JSON.parse(fs.readFileSync(process.argv[2]));
process.stdout.write(JSON.stringify(compare(rows),null,2)+'\n');
