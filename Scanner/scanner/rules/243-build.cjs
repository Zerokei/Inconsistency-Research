'use strict';
const base = require('./242-build.cjs');
const {parseSources} = require('./116-source-ast.cjs');
const {makeGate} = require('./128-gate.cjs');
const {indexSources,dynamicReceiver,roleEvidence,registryEvidence,receiverResolver} = require('./243-evidence.cjs');

function analyze(sources) {
  const {candidates,unresolved}=base.repaired.detect(sources);
  const baseline = base.screen(sources,candidates);
  if (!baseline.some(r=>['review','no_address_relation','secondary'].includes(r.stage))) return {baseline,rows:baseline,unresolved};
  const views=parseSources(sources).views;
  const ix=indexSources(views), resolve=receiverResolver(views), gate=makeGate(views);
  const rows=baseline.map(({candidate,stage})=>{
    const dynamic=candidate.edges.some(e=>dynamicReceiver(ix,e));
    if (stage!=='review' && !(dynamic && ['no_address_relation','secondary'].includes(stage))) return {candidate,stage};
    const role=dynamic ? roleEvidence(resolve,candidate) : [];
    if (stage!=='review') {
      if (!role.length) return {candidate,stage};
      const decision=gate(candidate);
      if (decision.lane==='defer') return {candidate,stage};
      stage='review';
    }
    const additional=[...role,...candidate.edges.flatMap(e=>registryEvidence(ix,e))];
    if (!additional.length) return {candidate,stage};
    const deps=new Map();
    for (const dep of [...additional,...candidate.dependencies])
      deps.set(JSON.stringify([dep.kind,dep.entry,dep.site]),dep);
    return {candidate:{...candidate,dependencies:[...deps.values()]},stage};
  });
  return {baseline,rows,unresolved};
}

function build(project,sources) {
  const {baseline,rows,unresolved}=analyze(sources);
  return {baseline,rows,unresolved,packets:base.packets(project,sources,rows.filter(r=>r.stage==='review').map(r=>r.candidate))};
}
module.exports={build,analyze};
