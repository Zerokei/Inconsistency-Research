'use strict';
// Independent evaluation side: no target identifiers or ground truth in build.cjs/taint inputs.
const fs=require('node:fs');
const path=require('node:path');
const {gunzipSync}=require('node:zlib');
const {createHash}=require('node:crypto');
const assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../..');
const read=name=>JSON.parse(fs.readFileSync(path.resolve(__dirname,name)));
const sha=b=>createHash('sha256').update(b).digest('hex');
const cfg=read('manifest.json');
const bytes=gunzipSync(fs.readFileSync(path.resolve(__dirname,cfg.registry_snapshot)));
assert.equal(sha(bytes),cfg.registry_sha256);
const registry=JSON.parse(bytes);
const inv=read(cfg.inventory);
const rows=JSON.parse(gunzipSync(fs.readFileSync(path.join(__dirname,'candidates.json.gz'))));
const mapping = read('../115-cross-contract-public-substep-scope/review.json').findings;
assert.deepEqual(rows.map(r=>r.project),inv.projects.map(p=>p.project_id));
const tasks=rows.flatMap(r=>r.tasks);
const lock=read('lock.json');
assert.deepEqual(new Set(tasks.map(t=>t.key)),new Set(Object.keys(lock.requests)));
const scorefile=path.join(__dirname,'adjudication.json');
const adjudication=fs.existsSync(scorefile)?read('adjudication.json'):null;
const matched=[
  {id:10,anchors:[['Security.sol',10],['Security.sol',15]]},
  {id:118,anchors:[['RabbitHoleReceipt.sol',2843],['RabbitHoleTickets.sol',2009]]},
  {id:96,anchors:[['Configurator.sol',154],['Configurator.sol',159]]},
  {id:86,anchors:[['Controller.sol',1688]]}
];
const positives=[];
const targets=cfg.targets.map(([case_id,finding_id,id])=>{
  const gt=mapping.find(f=>f.case_id===case_id && f.finding_id===finding_id);
  assert.equal(gt.mechanism_id,id);
  const c=registry.cases.find(x=>x.case_id===case_id);
  const project=inv.projects.find(x=>x.case_ids.includes(case_id));
  const evidence=matched.find(m=>m.id===id).anchors.map(([file,line])=>{
    const source=c.source_files.find(s=>s.path.endsWith('/'+file));
    const packet=tasks.find(t=>t.origin.project===project.project_id &&
      project.source_files.some(s=>s.path===t.origin.path && s.sha256===source.sha256) && t.origin.lines.includes(line));
    if (!packet) return {file,line,task:null};
    const piece=packet.packet.source[0];
    assert(piece.lines[0]<=line && piece.lines[1]>=line);
    const original=fs.readFileSync(path.join(root,source.path),'utf8').split(/\n/);
    assert.equal(piece.source.split(/\n/)[line-piece.lines[0]].trim(), original[line-1].trim());
    return {file,line,task:packet.key};
  });
  const ids=[...new Set(evidence.map(e=>e.task).filter(Boolean))];
  const confirmed=adjudication ? ids.filter(key=>{
    const r=adjudication.find(a=>a.task===key);
    return r?.mechanism===id && r.classification==='TP';
  }):[];
  positives.push(...confirmed);
  return {case_id,finding_id,mechanism:id,prior_coverage:gt.already_covered,queued:!!ids.length,
    evidence,matched_tasks:adjudication?confirmed:null};
});
const sum={};
for (const row of rows) for (const [key,num] of Object.entries(row.counts)) sum[key]=(sum[key]||0)+num;
const report={registry:cfg.registry_version,bundles:rows.length,inputs:rows.reduce((s,r)=>s+r.files,0),
  frontend_missing:rows.flatMap(r=>r.unresolved).length,counts:sum,queue:tasks.length,
  bundles_with_candidates:rows.filter(r=>r.tasks.length).length,targets_queued:targets.filter(t=>t.queued).length,
  targets_confirmed:adjudication?targets.filter(t=>t.matched_tasks.length).length:null,targets};
if(adjudication){
  const answers=read('taint-results.json');
  assert.equal(adjudication.length,tasks.length);
  assert.deepEqual(new Set(adjudication.map(a=>a.task)),new Set(tasks.map(t=>t.key)));
  for(const a of adjudication){
    const result=answers.find(r=>r.task===a.task);
    assert.equal(a.verdict,result.answer?.verdict||result.status);
    assert.equal(a.response_sha256,sha(fs.readFileSync(path.join(__dirname,'receipts',a.task+'-taint.json'))));
    if(a.classification==='TP') {assert.equal(a.verdict,'confirmed'); assert(positives.includes(a.task));}
  }
  report.candidate_verdicts=Object.fromEntries([...new Set(adjudication.map(a=>a.verdict))].map(v=>[v,adjudication.filter(a=>a.verdict===v).length]));
}
console.log(JSON.stringify(report,null,2));
