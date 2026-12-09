'use strict';
// Rebuild every nonempty 120 source bundle and verify retained packets byte for byte.
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const fs=require('node:fs');
const path=require('node:path');
const {execFile}=require('node:child_process');
const {promisify}=require('node:util');
const {build}=require('./build.cjs');
const {loadSources}=require('../116-cross-contract-source-authorization/build.cjs');
const inventory=require('../119-source-authorization-workload/inventory.json');
const routing=require('./routing.json');
const inputs=require('../121-receiver-storage-profile/inputs.json');
const runFile=promisify(execFile);
const projects=inventory.projects.filter(p=>inputs.some(r=>r.project_id===p.project_id));

function batch(index,dir) {
  const project=projects[index];
  const expected=inputs.filter(r=>r.project_id===project.project_id);
  const decisions=routing.filter(r=>r.project_id===project.project_id);
  const {decisions:actual,packets,secondaryPackets}=build(project.project_id,loadSources(project),{includeSecondary:true});
  assert.deepEqual(actual,decisions.map(({id,project_id,receiver,signature,...decision})=>decision));
  assert.deepEqual(expected.map(r=>r.id),decisions.map(r=>r.id));
  for (const [lane,group] of [['review',packets],['secondary',secondaryPackets]]) {
    const retained=expected.filter((_,i)=>decisions[i].lane===lane);
    assert.deepEqual(group.map(p=>p.id),retained.map(p=>p.id));
    for (const [i,p] of group.entries()) {
      const raw=JSON.stringify(p)+'\n';
      assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),retained[i].packet_sha256);
      if (dir) fs.writeFileSync(path.join(dir,lane,p.id+'.json'),raw,{flag:'wx'});
    }
  }
  return packets.length+secondaryPackets.length;
}

async function main() {
  if(process.argv[2]==='--batch') return batch(Number(process.argv[3]),process.argv[4]);
  if(process.argv.length!==2 && (process.argv.length!==4 || process.argv[2]!=='--packets-parent'))
    throw Error('Usage: node rebuild.cjs [--packets-parent existing-directory]');
  const dir=process.argv[3] && fs.mkdtempSync(path.join(process.argv[3],'caller-triage-'));
  if(dir) for(const lane of ['review','secondary']) fs.mkdirSync(path.join(dir,lane));
  let count=0;
  for(let i=0;i<projects.length;i+=2) {
    const group=projects.slice(i,i+2);
    const results=await Promise.all(group.map((_,j)=>runFile(process.execPath,
      [__filename,'--batch',String(i+j),...(dir?[dir]:[])])));
    count+=results.reduce((n,r)=>n+Number(r.stdout),0);
  }
  return {projects:projects.length,verified_packets:count,...(dir?{directory:dir}:{})};
}
main().then(result=>console.log(JSON.stringify(result))).catch(error=>{console.error(error);process.exitCode=1;});
