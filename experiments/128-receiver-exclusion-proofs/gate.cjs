'use strict';
const {makeGate:baselineGate}=require('../126-receiver-gate-triage/gate.cjs');
const {receiverResolver}=require('./context.cjs');
const {authorityAnalysis}=require('./authority.cjs');
const {ledgerProof,scopedTransfer}=require('./ledger.cjs');
const {localImmutableGate}=require('./immutable.cjs');
const {namespaceProof}=require('./namespace.cjs');
function makeGate(views) {
  const previous=baselineGate(views), resolve=receiverResolver(views), authorities=new Map();
  const immutable=localImmutableGate(views);
  return row=>{
    const baseline=previous(row);
    if (baseline.lane!=='review') return baseline;
    const ctx=resolve(row);
    let proof;
    if (ctx) {
      if (!authorities.has(ctx.rc)) authorities.set(ctx.rc,authorityAnalysis(ctx));
      proof=authorities.get(ctx.rc)(ctx.fn)||ledgerProof(ctx)||scopedTransfer(ctx)||namespaceProof(ctx);
    } else proof=immutable(row);
    if (!proof) return baseline;
    return {lane:'defer',tier:'verified_receiver',reason:proof.kind,baseline_reason:baseline.reason,proof};
  };
}
module.exports={makeGate};
