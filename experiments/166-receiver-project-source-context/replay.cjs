'use strict';
const fs=require('node:fs');
const path=require('node:path');
const {createHash}=require('node:crypto');
const assert=require('node:assert/strict');
const {loadSources}=require('../116-cross-contract-source-authorization/build.cjs');
const {detect}=require('../116-cross-contract-source-authorization/detector.cjs');
const {build}=require('../149-receiver-declaration-evidence/build.cjs');
const inventory=require('../119-source-authorization-workload/inventory.json').projects;
const cohort=require('../160-receiver-project-positive-controls/manifest.json');
const root=path.join(__dirname,'../..');
const commit='8c4c1f71221570b14a0479c216583342bd652d8d';
const archive='experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/acquisition/shared/rabbithole/'+commit;
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const bytes=name=>fs.readFileSync(path.join(root,name));
const provenance=JSON.parse(bytes(archive+'/snapshot.provenance.json'));
assert.equal(provenance.revision,commit);
function archived(name){
  const p=archive+'/'+name,raw=bytes(p);
  assert.equal(sha(raw),provenance.files.find(f=>f.path===name).sha256);
  return {path:p,sha256:sha(raw),text:raw.toString('utf8'),target_scope:null};
}
function config(){
  const parent=archived('contracts/QuestFactory.sol');
  const custody=[];
  for(const name of ['RabbitHoleReceipt','RabbitHoleTickets']){
    const original=archived('contracts/'+name+'.sol');
    const registered='datasets/test_cases/rabbithole-h1/buggy/'+name+'.sol';
    const unit=bytes(registered).toString('utf8');
    const marker='contract '+name+' ';
    assert.equal(original.text.split(marker).length,2);
    const body=original.text.slice(original.text.indexOf(marker)).trimEnd();
    assert.equal(unit.split(body).length,2);
    custody.push({registered,registered_sha256:sha(Buffer.from(unit)),release:original.path,
      release_sha256:original.sha256,contract_body_sha256:sha(Buffer.from(body))});
  }
  return {experiment:166,registry_version:cohort.registry_version,registry_sha256:cohort.registry_sha256,
    registry_snapshot:cohort.registry_snapshot,source_inventory:cohort.source_inventory,
    question:'对既有按项目隔离的两项阳性，仅补回来源可核实的生产调用方，是否改变已知分支的候选覆盖？',
    cohort:cohort.cohort,coverage:'重复实验 160 的同一两项目，已知旧结果，属于诊断性配对，不能作为新的盲测。仅投影已登记的两个来源分支，不以其他入口数量作 FP。',
    supplement:{project:'2023-01-rabbithole',path:parent.path,sha256:parent.sha256,commit,provenance:archive+'/snapshot.provenance.json',
                provenance_sha256:sha(bytes(archive+'/snapshot.provenance.json')),custody},
    budget:'两项目本地重建注册输入与补源输入。分别记录首个静态候选、实际默认分流和是否到达 Taint；若已知目标进入队列，归档该中性包供后续语义裁决。缺失 Decider 回执单列。',
    hashes:{'replay.cjs':sha(fs.readFileSync(__filename)),'160_manifest':sha(bytes('experiments/160-receiver-project-positive-controls/manifest.json')),
      '160_results':sha(bytes('experiments/160-receiver-project-positive-controls/results.json'))}};
}
function evaluate(cfg){
  const reports=[], packets=[];
  for(const project of cfg.cohort){
    const p=inventory.find(x=>x.project_id===project.project);
    const sources=loadSources(p);
    const supplemental=project.project===cfg.supplement.project;
    const variants=supplemental ? [['registered',sources],['supplemented',[...sources,archived('contracts/QuestFactory.sol')]]] :
                                  [['registered',sources]];
    for(const [variant,units] of variants){
      const raw=detect(units);
      const flow=build(p.project_id,units);
      assert.equal(flow.decider.mode,'apply');
      // Evaluation projection is downstream of the unmodified neutral build.
      const matches=row=>project.branch_reference===118 ?
        row.receiver==='RabbitHoleReceipt' && /^mint\(/.test(row.signature) :
        row.receiver==='LaunchpadLockableStaking' && /^receiveUpPool\(/.test(row.signature);
      const hits=flow.packets.filter(matches);
      reports.push({project:p.project_id,variant,raw:raw.candidates.length,raw_target:raw.candidates.filter(matches).length,
        decider:flow.decider.decisions.length,decider_statuses:flow.decider.decisions.map(d=>d.status),
        queued:flow.packets.length,queued_target:hits.length,known_target_packets:hits.map(p=>({id:p.id,sha256:sha(JSON.stringify(p))}))});
      for(const pk of hits)packets.push(pk);
    }
  }
  return {reports,packets};
}
const action=process.argv[2],cfg=config();
const write=(n,x)=>fs.writeFileSync(path.join(__dirname,n),JSON.stringify(x,null,2)+'\n',{flag:'wx'});
if(action==='freeze')write('manifest.json',cfg);
else {
  assert.deepEqual(cfg,require('./manifest.json'));
  const {reports,packets}=evaluate(cfg);
  if(action==='run'){
    write('results.json',reports);
    if(packets.length)write('target-packets.json',packets);
  } else if(action==='verify'){
    assert.deepEqual(reports,require('./results.json'));
    if(packets.length)assert.deepEqual(packets,require('./target-packets.json'));
  } else throw Error('Use freeze, run or verify');
  console.log(reports);
}
