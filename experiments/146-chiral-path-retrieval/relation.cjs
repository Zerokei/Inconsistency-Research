'use strict';

// Pure request construction: each call is a fresh, tool-free conversation.
const fs=require('node:fs');
const path=require('node:path');
const zlib=require('node:zlib');
const assert=require('node:assert/strict');
const {sha}=require('../73-smt-path-feasibility/ast.cjs');
const {parseSources}=require('../116-cross-contract-source-authorization/source-ast.cjs');
const {loadSources}=require('../116-cross-contract-source-authorization/build.cjs');
const cfg=require('./manifest.json');
const relationInstruction='只读本对两条路径的源码，先判是否有独立可解释的业务对应。输出 verdict (keep/maybe/reject)、type、rationale、evidence（源码片段 ID 数组）与 uncertainty。允许单项/批量、包装/核心、预测/执行、逆向、生命周期或其他有证据的类型。只解释路径关系，保留未知。';
const obligationInstruction='根据给定关系及前提，检查双方是否承担同一项授权义务。说明操作人、代表的主体、对象和合法例外。输出 source_supported、compatible 或 unresolved，以及规则、方向和证据。仅评估给定源码中的策略，不推测外部事故。';
function relation(packet) {
  return {instructions:relationInstruction,tools:[],input:{...packet}};
}
function obligation(packet,decision) {
  assert(['keep','maybe','reject'].includes(decision.verdict));
  const ids=new Set(packet.source.map(s=>s.id));
  assert(Array.isArray(decision.evidence) && decision.evidence.every(k=>ids.has(k)));
  assert(['type','rationale','uncertainty'].every(k=>typeof decision[k]==='string'));
  assert(decision.rationale.trim() && decision.type.trim());
  if(decision.verdict==='reject') return null;
  if(decision.verdict==='keep') assert(decision.evidence.length);
  return {instructions:obligationInstruction,tools:[],input:{...packet,relation:decision}};
}
function packets(spec,snapshot) {
  const sources=loadSources(spec).map((s,i)=>({...s,path:'u'+(i+1),unit:s.path.split('/buggy/')[1]}));
  const {views,unresolved}=parseSources(sources);
  assert(!unresolved.length);
  const methods=new Map();
  for(const v of views) for(const top of v.tree.nodes) {
    for(const n of top.nodeType==='ContractDefinition'?top.nodes:[top]) {
      if (!['FunctionDefinition','ModifierDefinition'].includes(n.nodeType)) continue;
      const loc=v.location(n);
      methods.set(v.path+':'+loc.start,{declaration:n.name,code:v.text.slice(loc.start,loc.end)});
    }
  }
  const entries=new Map(snapshot.entries.map(e=>[e.id,e]));
  const requests=new Map(), arms=[];
  for(const ranked of snapshot.ranks.slice(1)) {
    const top=[];
    for(const row of ranked.slice(0,cfg.K)) {
      const source=new Map();
      const localID=k=>{
        if (!source.has(k)) {
          assert(methods.has(k));
          source.set(k,{id:'src'+(source.size+1),...methods.get(k)});
        }
        return source.get(k).id;
      };
      const paths=row.pair.map((id,i)=>{
        const entry=entries.get(id),slice=entry.slices[row.slices[i]];
        // A resolved internal helper identifies part of the selected slice. Include only
        // this pair's helpers, with a stable list of evidence IDs for that side.
        const facts=snapshot.witnessFacts[id+'#'+row.slices[i]];
        const route=slice.route.map(localID);
        const helpers=facts.helpers.map(localID);
        return {entry:id,kind:slice.kind,route,helpers,branches:slice.branches,callSites:slice.sites};
      });
      const packet={paths,source:[...source.values()]};
      const first=relation(packet), h=sha(JSON.stringify(first));
      requests.set(h,first);
      top.push(h);
    }
    arms.push(top);
  }
  return {requests,arms};
}
if(require.main===module) {
  const inv=JSON.parse(fs.readFileSync(path.resolve(__dirname,cfg.source_inventory)));
  const details=[];
  for(const s of inv.projects) {
    const raw=JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(__dirname,'frozen',s.id+'.json.gz'))));
    const {requests,arms}=packets(s,raw);
    assert(arms.every(a=>a.length===cfg.K));
    for(const first of requests.values()) {
      const packet=first.input;
      assert(packet.paths.length===2 && packet.source.length && !JSON.stringify(first).includes('datasets/test_cases/'));
      const demo={verdict:'reject',type:'synthetic unit check',rationale:'fixture',evidence:[],uncertainty:''};
      assert.equal(obligation(packet,demo),null);
      for(const verdict of ['keep','maybe']) {
        const next=obligation(packet,{...demo,verdict,evidence:[packet.source[0].id]});
        assert.deepEqual(next.input.paths,packet.paths);
        assert.deepEqual(next.input.source,packet.source);
      }
    }
    details.push({id:s.id,perArm:arms.map(a=>a.length),unique:requests.size,requestDigests:arms});
  }
  const data=JSON.stringify(details,null,2)+'\n';
  const out=path.join(__dirname,'request-index.json');
  if(process.argv[2]==='--freeze') fs.writeFileSync(out,data,{flag:'wx'});
  else assert.equal(fs.readFileSync(out,'utf8'),data);
  console.log(details.reduce((n,d)=>n+d.unique,0),'distinct single-pair relation requests checked; zero inference.');
}
module.exports={relation,obligation,packets};
