'use strict';
const path=require('node:path');
const fs=require('node:fs');
const os=require('node:os');
const {spawnSync}=require('node:child_process');
const {build:buildStatic}=require('../128-receiver-exclusion-proofs/build.cjs');

function applyDecisions(result,decisions,mode='shadow') {
  if (!['shadow','apply'].includes(mode)) throw new Error('Unknown Decider mode');
  const byId=new Map();
  for (const d of decisions) byId.set(d.task_id,byId.has(d.task_id)?null:d);
  const kept=[],deferred=[],recommendations=[];
  for (const packet of result.packets) {
    const d=byId.get(packet.id);
    const canDefer=d?.status==='answered' && ['compliant','out_of_scope'].includes(d.choice) &&
      d.route==='defer' && d.packet_complete===true &&
      packet.coverage?.incomplete===false && packet.coverage?.truncated===false;
    if (canDefer) recommendations.push(packet.id);
    if (canDefer && mode==='apply') deferred.push(packet);
    else kept.push(packet);
  }
  return {...result, packets:kept, decider:{mode,decisions,recommendations,deferredPackets:deferred}};
}

function postBuild(result,{mode='shadow',receipts,live=false}={}) {
  if (!['shadow','apply'].includes(mode)) throw new Error('Unknown Decider mode');
  if (!result.packets.length) return applyDecisions(result,[],mode);
  const cli=path.join(__dirname,'stage.py');
  const directory=receipts?path.resolve(receipts):live?fs.mkdtempSync(path.join(os.tmpdir(),'post-builder-decider-')):null;
  const args=['run','--offline','python',cli,...(directory?['--receipts',directory]:[]),...(live?['--live']:[])];
  const worker=spawnSync('uv',args,{cwd:path.resolve(__dirname,'../..'),input:JSON.stringify(result.packets),
    encoding:'utf8',maxBuffer:16*1024*1024});
  if (!worker.error && worker.status===0) {
    const routed=applyDecisions(result,JSON.parse(worker.stdout),mode);
    if (directory) routed.decider.receipts=directory;
    return routed;
  }
  const unavailable=result.packets.map(p=>({task_id:p.id,status:'stage_unavailable',route:'taint'}));
  return applyDecisions(result,unavailable,mode);
}

function build(projectId,sources,{includeSecondary=false,...options}={}) {
  return postBuild(buildStatic(projectId,sources,{includeSecondary}),options);
}
module.exports={build,postBuild,applyDecisions};
