'use strict';
const {makeGate:baselineGate}=require('./126-gate.cjs');
const {receiverResolver}=require('./128-context.cjs');
const {authorityAnalysis}=require('./128-authority.cjs');
const {ledgerProof,scopedTransfer}=require('./128-ledger.cjs');
const {localImmutableGate}=require('./128-immutable.cjs');
const {namespaceProof}=require('./128-namespace.cjs');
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
