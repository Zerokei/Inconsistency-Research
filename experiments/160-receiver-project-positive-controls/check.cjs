'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {gunzipSync} = require('node:zlib');
const assert = require('node:assert/strict');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {detect} = require('../116-cross-contract-source-authorization/detector.cjs');
const {build} = require('../149-receiver-declaration-evidence/build.cjs');
const dir = __dirname;
const root = path.join(dir,'../..');
const read = f => fs.readFileSync(path.join(root,f));
const hash = b => createHash('sha256').update(b).digest('hex');
const data = f => JSON.parse(read(f));
const old = 'experiments/115-cross-contract-public-substep-scope/review.json';
const inventory = 'experiments/119-source-authorization-workload/inventory.json';
const split = 'experiments/134-receiver-decider-apply/results.json';
const controls = 'experiments/155-receiver-project-controls/manifest.json';
const registry = 'experiments/148-receiver-origin-authority/registry-236.json.gz';
const projects = data(inventory).projects;
const families = p => p.historical_projects.map(n => n.toLowerCase().replace(/\s*·\s*\d{4}-\d{2}$/,''));
function frozen() {
  const training = projects.filter(p => p.development || data(split).queues_by_project.some(g => g.project_id === p.project_id && g.queued.length) ||
    Object.hasOwn(data(controls).tasks,p.project_id));
  const names = new Set(training.flatMap(families)), hashes = new Set(training.flatMap(p => p.source_files.map(s => s.sha256)));
  const cohort = [], excluded = [];
  const bytes = gunzipSync(read(registry)), reg = JSON.parse(bytes);
  assert.equal(hash(bytes),data('experiments/149-receiver-declaration-evidence/manifest.json').registry_sha256);
  const records = data(old).findings.filter(r => r.verdict === 'partial');
  for (const r of records) {
    const c = reg.cases.find(c => c.case_id === r.case_id);
    assert(c.directory.startsWith('datasets/test_cases/'));
    const owners = projects.filter(p => p.case_ids.includes(c.case_id));
    assert.equal(owners.length,1);
    const p = owners[0];
    const tracked = {project:p.project_id,case_id:r.case_id,finding:r.finding_id,branch_reference:r.mechanism_id};
    if (training.includes(p) || families(p).some(n => names.has(n)) || p.source_files.some(s => hashes.has(s.sha256))) {
      excluded.push(tracked);
    } else {
      cohort.push({...tracked, sources:p.source_files.map(s => ({path:s.path,sha256:s.sha256}))});
    }
  }
  assert.equal(new Set(cohort.map(r => r.branch_reference)).size,cohort.length);
  const dependencies = [registry,old,inventory,split,controls,
    'experiments/160-receiver-project-positive-controls/check.cjs','experiments/149-receiver-declaration-evidence/build.cjs',
    'experiments/134-receiver-decider-apply/build.cjs','experiments/116-cross-contract-source-authorization/detector.cjs'];
  return {experiment:160,registry_version:reg.registry_version,registry_sha256:hash(bytes),registry_snapshot:registry,
    source_inventory:inventory,question:'已确认来源授权分支在按项目隔离的旧案中能否进入默认流程并被确认？',
    selection:'实验 115 的全部 partial 分支。排除全部 149 开发/调优项目和 155 对照项目，按项目、同名协议及源码文件字节去重。沿用已归档复合 GT 的来源子命题，只评估该分支。',
    independence:'本轮与 Taint 开发队列按项目分离；早先的 GT 范围评审和全库静态统计已见这些项目与候选量，是回顾性对照。',
    scoring:'每一冻结分支为独立分母。任务未进入 Taint 也计 FN；若有报警需逐根因评估，再计算 P/R。既有分支与开发集 10 GT 分开计数。',
    budget:'两项目以本地注册生产源码运行既有默认入口，禁止加入修复版或从标签构造任务。已有推理回执按哈希重放。若出现新的排队入口，另存待评状态。',
    cohort,excluded,hashes:Object.fromEntries(dependencies.map(f => [f,hash(read(f))]))};
}
function evaluate(cfg) {
  const results = cfg.cohort.map(r => {
    const p = projects.find(p => p.project_id === r.project);
    const sources = loadSources(p);
    // Only the ordinary production inputs and opaque scope ID enter these two calls.
    const raw = detect(sources);
    const flow = build(p.project_id,sources);
    assert.equal(flow.decider.mode,'apply');
    const digest = rows => hash(JSON.stringify(rows));
    return {project:r.project,branch_reference:r.branch_reference,raw:raw.candidates.length,raw_sha256:digest(raw.candidates),
      unresolved_sites:new Set(raw.unresolved.filter(row => row.site).map(row => JSON.stringify([row.site.path,row.site.start]))).size,
      decider:flow.decider.decisions.length,queued:flow.packets.length,packets_sha256:digest(flow.packets),
      outcome:flow.packets.length ? 'needs_root_adjudication' : 'FN'};
  });
  const pending = results.filter(r => r.outcome !== 'FN').length;
  return {registry_version:cfg.registry_version,results,expected:results.length,pending,FN:results.length-pending,
    TP:pending ? null : 0,FP:pending ? null : 0,Other_TP:pending ? null : 0,precision:null,recall:pending ? null : 0};
}
const action = process.argv[2];
const cfg = frozen();
const write = (name,obj) => fs.writeFileSync(path.join(dir,name),JSON.stringify(obj,null,2)+'\n',{flag:'wx'});
if (action === 'freeze') write('manifest.json',cfg);
else {
  assert.deepEqual(cfg,require('./manifest.json'));
  const results = evaluate(cfg);
  if (action === 'run') write('results.json',results);
  else if (action === 'verify') assert.deepEqual(results,require('./results.json'));
  else throw Error('Use freeze, run or verify');
  console.log(JSON.stringify(results));
}
