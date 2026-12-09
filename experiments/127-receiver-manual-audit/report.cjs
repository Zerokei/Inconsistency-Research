'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const here = __dirname;
const root = path.resolve(here,'../..');
const load = file => JSON.parse(fs.readFileSync(path.join(here,file)));
const cohort=load('cohort.json');
const reviews=[1,2,3,4].flatMap(i=>load('batch-'+i+'.json'));
assert.equal(cohort.length,112);
assert.deepEqual(reviews.map(r=>r.id),cohort.map(r=>r.id));
assert.deepEqual(reviews.map(r=>r.number),cohort.map(r=>r.number));
const groups={exclude:'有直接排除证据',conditional:'有条件排除',retain:'有理由保留',unknown:'证据不足'};
const gates={explicit:'显式身份门',scoped:'按主体或对象限定',none:'未见相应检查',unknown:'未确定'};
const inventory=load('../119-source-authorization-workload/inventory.json');
const gt=new Map(load('../120-source-authorization-address-relation/development-evaluation.json').findings.map(f=>[f.task_id,f.mechanism_id]));
const random=new Set(load('../125-receiver-control-sample/sample.json').map(r=>r.id));
const previous=load('../126-receiver-gate-triage/routing.json');
const primary=previous.filter(r=>r.lane==='review');
assert.deepEqual(primary.map(r=>r.id),cohort.map(r=>r.id));
assert.equal(new Set(cohort.map(c=>c.id)).size,112);
assert.equal(gt.size,11);
assert.ok([...gt.keys()].every(id=>cohort.some(c=>c.id===id)));
const evidenceFiles = new Map();
function check(site,project) {
  assert.ok(Number.isInteger(site.line) && site.line>0,JSON.stringify(site));
  const full=path.resolve(root,site.path);
  assert.ok(full.startsWith(root+path.sep));
  const spec=project.source_files.find(s=>s.path===site.path);
  assert.ok(spec,'Evidence outside inventory '+site.path);
  if(!evidenceFiles.has(full)) {
    const bytes=fs.readFileSync(full);
    assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'),spec.sha256);
    evidenceFiles.set(full,bytes.toString('utf8').split('\n'));
  }
  assert.ok(evidenceFiles.get(full)[site.line-1]?.trim(),site.path+':'+site.line);
}
const link=(label,s)=>'['+label+']('+path.relative(here,path.join(root,s.path))+'#L'+s.line+')';
const display = str=>str.replaceAll('|','\\|').replaceAll('\n',' ');
const lines=['# 112 个接收入口的逐项复核','','编号为本次任务序号。每行列出任务包中的全部候选调用点，接口匹配取登记的 B 实现；源码边不代表部署时实例已验证。证据链接分别定位接收端及必要的辅助函数或配置写点。','',
'| 序号 | 项目 | 所有上游调用点 A.f | B.g | caller 检查 | 对本模式的结论 | 依据及适用边界 |',
'|---:|---|---|---|---|---|---|'];
for(const [i,r] of reviews.entries()) {
  const task=cohort[i], project=inventory.projects.find(p=>p.project_id===task.project);
  assert.ok(Object.hasOwn(groups,r.decision)&&Object.hasOwn(gates,r.gate),task.id);
  assert.ok(r.reason && r.mechanism && r.evidence.length,task.id);
  for(const s of [task.entry,...task.edges.map(e=>e.site),...r.evidence])check(s,project);
  const edges=task.edges.map(e=>link(e.caller+'.'+e.signature.split('(')[0]+' L'+e.site.line,e.site));
  const evidence=r.evidence.map(s=>link(path.basename(s.path)+' L'+s.line,s)).join(' · ');
  lines.push('| '+[r.number,task.project,edges.join(' · '),link(task.receiver+'.'+task.signature,task.entry),gates[r.gate],groups[r.decision],display(r.reason)+' '+evidence].join(' | ')+' |');
}
const counts=rr=>Object.fromEntries(Object.keys(groups).map(k=>[k,rr.filter(r=>r.decision===k).length]));
const summary={n:112,edges:cohort.reduce((n,c)=>n+c.edges.length,0),all:counts(reviews),nonDevelopmentGT:counts(reviews.filter(r=>!gt.has(r.id))),
 developmentGT:reviews.filter(r=>gt.has(r.id)).map(r=>({number:r.number,mechanism_id:gt.get(r.id),decision:r.decision})),
 prior_random_overlap:counts(reviews.filter(r=>random.has(r.id))),
 prior_routing_reason:Object.fromEntries([...new Set(primary.map(r=>r.reason))].map(reason=>{
   const group=reviews.filter((r,i)=>primary[i].reason===reason);
   return [reason,{n:group.length,explicit:group.filter(r=>r.gate==='explicit').length,dispositions:counts(group)}];
 })),
 gate_x_decision:Object.fromEntries(Object.keys(gates).map(g=>[g,counts(reviews.filter(r=>r.gate===g))])),
 projects:Object.fromEntries([...new Set(cohort.map(c=>c.project))].map(p=>[p,counts(reviews.filter((r,i)=>cohort[i].project===p))]))};
if(process.argv[2]==='--table')console.log(lines.join('\n'));
else console.log(JSON.stringify(summary,null,2));
