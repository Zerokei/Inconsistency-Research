'use strict';
const {detect} = require('../116-cross-contract-source-authorization/detector.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {buildTasks} = require('../116-cross-contract-source-authorization/task-builder.cjs');
const {route} = require('../117-source-authorization-triage/route.cjs');
const {classify} = require('../120-source-authorization-address-relation/triage.cjs');
const {makeGate} = require('./gate.cjs');

// Normal source-to-task path. Only the retained candidates reach TaskBuilder;
// the per-entry decision stays outside the unchanged Taint input.
function build(projectId,sources,{includeSecondary=false}={}) {
  const first = route(sources,detect(sources).candidates).filter(r=>r.lane==='review').map(r=>r.candidate);
  const relations = classify(sources,first);
  const cohort = first.filter((_,i)=>relations[i].retained);
  const gate = makeGate(cohort.length ? parseSources(sources).views : []);
  const decisions = cohort.map(gate);
  function packetsFor(lane) {
    const candidates=cohort.filter((_,i)=>decisions[i].lane===lane);
    return buildTasks(sources,{candidates},{scopeId:projectId});
  }
  return {decisions,packets:packetsFor('review'),
    ...(includeSecondary && {secondaryPackets:packetsFor('secondary')})};
}
module.exports={build};
