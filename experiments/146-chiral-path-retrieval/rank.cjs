'use strict';

const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const zlib=require('node:zlib');
const assert=require('node:assert/strict');
const {loadSources}=require('../116-cross-contract-source-authorization/build.cjs');
const {parseSources}=require('../116-cross-contract-source-authorization/source-ast.cjs');
const {indexSources,callerContext,summarize,empty,merge,words,params,norm,fields}=require('./graph.cjs');
const {walk}=require('../73-smt-path-feasibility/ast.cjs');
const cfg=require('./manifest.json');
const hash=s=>crypto.createHash('sha256').update(s).digest('hex');
const families=[['buy','sell'],['mint','burn'],['deposit','withdraw'],['increase','decrease'],['add','remove'],['lock','unlock'],['create','update','cancel'],['preview','execute']];
const readonly=m=>['pure','view'].includes(m.node.stateMutability);
const contextKey=(m,b)=>m.key+JSON.stringify([...b]);
const contains=(path,prefix)=>prefix.length<=path.length && prefix.every((x,i)=>x===path[i]);
function pathProfiles(ctx,entry,cache) {
  const entryID=ctx.runtime.node.name+'/'+entry.sig;
  const nameWords=words(entry.node.name);
  const whole=empty(), slices=[], retained=new Set(), visited=new Set(), reached=new Set();
  const stats={atDepth:0,atContext:0,atSlice:0,cycle:0};
  function store(kind,names,f,branches=[],sites=[]) {
    const key=JSON.stringify([kind,names,branches,sites]);
    if (retained.has(key)) return;
    retained.add(key);
    if (slices.length>=cfg.max_slices_per_entry) {stats.atSlice++;return;}
    slices.push({kind,route:names,branches,sites,f});
  }
  const env=new Map(params(entry.node).map(p=>[p.name,norm(p.name)]));
  const queue=[{context:ctx,m:entry,env,route:[],stack:[],prefix:empty(),branches:[],sites:[]}];
  for (let i=0;i<queue.length;i++) {
    const {context,m,env,route,stack,prefix,branches,sites}=queue[i];
    const key=context.storageId+'/'+contextKey(m,env);
    const id=m.key;
    let info=cache.get(key);
    if (!info) {info=summarize(context,m,env);cache.set(key,info);}
    const local=merge(...info.buckets.map(b=>b.f));
    if (!visited.has(key)) {
      visited.add(key);
      for(const k of fields) for(const v of local[k]) whole[k].add(v);
    }
    reached.add(id);
    const chain=[...route,id];
    if (!route.length) store('single',chain,local);
    // A path to a callee carries only facts outside a conditional or in that callee's arm.
    const compatible=(trail,until=Infinity)=>merge(prefix,...info.buckets.filter(b=>b.at<=until && contains(trail,b.trail)).map(b=>b.f));
    const forkSites=new Set();
    for(const [tag,{parent,at,end}] of info.choices) {
      const successors=side=>{
        const trail=[...parent,tag+'='+side];
        const evidence=info.buckets.filter(b=>contains(b.trail,trail));
        return new Set(evidence.flatMap(b=>[...b.f.helpers,...b.f.external]));
      };
      const sides=['T','F'].map(successors);
      if (!sides.every(s=>s.size) || (sides[0].size===sides[1].size && [...sides[0]].every(x=>sides[1].has(x)))) continue;
      forkSites.add(tag);
      store('fork',chain,compatible(parent,at),[...branches,tag+'=*'],sites);
      for(const side of ['T','F']) {
        const arm=[...parent,tag+'='+side];
        store('arm',chain,compatible(arm,end),[...branches,tag+'='+side],sites);
      }
    }
    const successors=new Set(info.edges.map(e=>e.callee.key));
    const graphFork=context.storageId+'/'+id+'/next';
    if(successors.size>1) store('call-fork',chain,compatible([],Math.min(...info.edges.map(e=>e.at))-1),[...branches,graphFork+'=*'],sites);
    if (info.edges.length===0) {
      if(route.length) store('chain',chain,compatible([]),branches,sites);
      continue;
    }
    for (const edge of info.edges) {
      const next=edge.callee;
      if ([...stack,m].includes(next)) {stats.cycle++;continue;}
      if (chain.length>cfg.max_call_depth) {stats.atDepth++;continue;}
      if (queue.length>=cfg.max_contexts_per_entry) {stats.atContext++;continue;}
      const decisions=edge.trail.filter(s=>forkSites.has(s.slice(0,-2)));
      if(successors.size>1) decisions.push(graphFork+'='+next.key);
      queue.push({context:edge.context,m:next,env:new Map(edge.args),route:chain,stack:[...stack,m],prefix:compatible(edge.trail,edge.at),branches:[...branches,...decisions],sites:[...sites,m.view.path+'@byte:'+edge.at]});
    }
  }
  for(const s of [...slices,{f:whole}]) nameWords.forEach(t=>s.f.names.add(t));
  return {id:entryID,decl:entry.key,entry,whole,slices,stats,reached};
}
function build(views) {
  const index=indexSources(views), result=[];
  for (const runtime of index.roots) {
    const ctx=callerContext(runtime,index), cache=new Map();
    const mutable=[...ctx.entries.values()].filter(e=>!readonly(e)).map(e=>pathProfiles(ctx,e,cache));
    const used=new Set(mutable.flatMap(e=>[...e.reached]));
    const read=[...ctx.entries.values()].filter(e=>{
      if(!readonly(e)) return false;
      const parts=words(e.node.name);
      if(used.has(e.key) || parts.some(w=>['quote','preview'].includes(w))) return true;
      return parts.some(w=>['price','fee','fees'].includes(w)) && [...walk(e.node.body)].some(n=>
        n.nodeType==='BinaryOperation' && ['+','-','*','/'].includes(n.operator) ||
        n.nodeType==='FunctionCall' && n.kind!=='typeConversion');
    });
    result.push(...mutable,...read.map(e=>pathProfiles(ctx,e,cache)));
  }
  assert.equal(new Set(result.map(e=>e.id)).size,result.length);
  return result.sort((a,b)=>a.id.localeCompare(b.id));
}
function overlap(a,b) {
  if (!a.size || !b.size) return 0;
  if(a.size>b.size) [a,b]=[b,a];
  let count=0;
  for (const v of a) if (b.has(v)) count++;
  return 2*count/(a.size+b.size);
}
const normalizedEffects=new WeakMap();
function effects(f) {
  if (normalizedEffects.has(f)) return normalizedEffects.get(f);
  const reverseTransfers=new Set(), reverseWrites=new Set(), signedWrites=new Set();
  const inverse={'+=':'-','++':'-','-=':'+','--':'+'};
  for(const signal of f.directions) {
    const at=signal.lastIndexOf('|'), op=signal.slice(at+1);
    if(inverse[op]) {
      signedWrites.add(signal.slice(0,at)+'|'+(inverse[op]==='+'?'-':'+'));
      reverseWrites.add(signal.slice(0,at)+'|'+inverse[op]);
    }
  }
  for(const flow of f.flows) {
    const [asset,movement]=flow.split('|'), [from,to]=movement.split('>');
    reverseTransfers.add(asset+'|'+to+'>'+from);
  }
  const result={reverseTransfers,reverseWrites,signedWrites};
  normalizedEffects.set(f,result);
  return result;
}
function namedRelation(a,b) {
  const nameMatch=overlap(a,b);
  const inverse=families.some(group=>group.some(x=>a.has(x) && group.some(y=>y!==x && b.has(y))));
  return Math.max(nameMatch,inverse?0.4:0);
}
function forkMatch(a,b) {
  for(const left of a) for(const right of b) {
    const split=left.lastIndexOf('=');
    if(left!==right && !left.endsWith('=*') && !right.endsWith('=*') &&
       left.slice(0,split)===right.slice(0,right.lastIndexOf('='))) return 1;
  }
  return 0;
}
function compare(p,q,nameScore,explain=false) {
  const a=p.f,b=q.f;
  const rw=Math.max(overlap(a.write,b.read),overlap(a.read,b.write));
  const ea=effects(a),eb=effects(b);
  const storage=Math.max((overlap(a.read,b.read)+overlap(a.write,b.write)+rw)/3,overlap(ea.signedWrites,eb.reverseWrites));
  const calls=Math.max(overlap(a.helpers,b.helpers),overlap(a.external,b.external));
  const actor=Math.max(overlap(a.actors,b.actors),overlap(a.flows,b.flows),overlap(a.flows,eb.reverseTransfers));
  const objects=overlap(a.cells,b.cells);
  const fork=forkMatch(p.branches,q.branches);
  const w=cfg.weights;
  const fixed=w.storage*storage+w.calls*calls+w.names*nameScore+w.actors_value*actor+w.forks*fork;
  // Replace the object contribution within its existing weight. Sender-index evidence has one vote in this group.
  const joint=overlap(a.joint,b.joint);
  if(explain) return {storage,calls,names:nameScore,actors_value:actor,objects,forks:fork,joint};
  const scaled=x=>Math.round(x*1e6);
  return [scaled(fixed+w.objects*objects),scaled(fixed+w.objects*Math.max(objects,joint))];
}
function run(spec) {
  const inputs=loadSources(spec).map((v,i)=>({...v,unit:v.path.split('/buggy/')[1],path:'u'+(i+1)}));
  const {views,unresolved}=parseSources(inputs);
  assert.equal(views.length,inputs.length);assert.equal(unresolved.length,0);
  const entries=build(views);
  const ranks=[[],[],[]], native=[];
  function addNative(item) {
    if (native.length===cfg.K && item.score<native.at(-1).score) return;
    native.push(item);native.sort((a,b)=>b.score-a.score || a.key.localeCompare(b.key));
    if(native.length>cfg.K) native.pop();
  }
  for (let i=0;i<entries.length;i++) for (let j=i;j<entries.length;j++) {
    const a=entries[i],b=entries[j], same=i===j;
    if (!same && a.decl===b.decl) continue;
    const pair=[a.id,b.id],key=hash(pair.join('\n'));
    const nameScore=namedRelation(a.whole.names,b.whole.names);
    const overall=compare({f:a.whole,branches:[]},{f:b.whole,branches:[]},nameScore)[0];
    const best=[-1,-1], witness=[null,null];
    for(let l=0;l<a.slices.length;l++) for(let r=same?l+1:0;r<b.slices.length;r++) {
      const p=a.slices[l],q=b.slices[r];
      if(same && !forkMatch(p.branches,q.branches)) continue;
      const scores=compare(p,q,nameScore);
      for(const k of [0,1]) if(scores[k]>best[k]) {best[k]=scores[k];witness[k]=[l,r];}
      if(native.length<cfg.K || scores[0]>=native.at(-1).score)
        addNative({score:scores[0],key:key+':'+l+':'+r,pair,slices:[l,r]});
    }
    if (!same) {
      ranks[0].push({key,pair,score:overall});
      for(const k of [0,1]) ranks[k+1].push({key,pair,score:best[k],slices:witness[k]});
    }
  }
  for(const arm of ranks) arm.sort((a,b)=>b.score-a.score||a.key.localeCompare(b.key));
  const byID=new Map(entries.map(e=>[e.id,e]));
  const witnessFacts=new Map();
  const asJSON=f=>Object.fromEntries(fields.map(k=>[k,[...f[k]].sort()]));
  for(const [arm,rows] of ranks.entries()) for(const row of rows.slice(0,cfg.K)) {
    const [a,b]=row.pair.map(id=>byID.get(id));
    const take=(e,i)=>{
      const selected=arm?e.slices[row.slices[i]]:{f:e.whole,branches:[]};
      witnessFacts.set(e.id+'#'+(arm?row.slices[i]:'summary'),asJSON(selected.f));
      return selected;
    };
    row.components=compare(take(a,0),take(b,1),namedRelation(a.whole.names,b.whole.names),true);
  }
  const catalog=Object.create(null);
  for(const v of views) for(const n of v.tree.nodes) {
    const children=n.nodeType==='ContractDefinition'?[n,...n.nodes]:[n];
    for(const child of children) if(['FunctionDefinition','ModifierDefinition','VariableDeclaration','ContractDefinition'].includes(child.nodeType)) {
      const loc=v.location(child);
      catalog[v.path+':'+loc.start]={name:(n===child?'':n.name+'.')+child.name,file:v.path,line:loc.startLine};
    }
  }
  const compact=entries.map(e=>({id:e.id,decl:e.decl,view:readonly(e.entry),stats:e.stats,
    slices:e.slices.map(p=>({kind:p.kind,route:p.route,branches:p.branches,sites:p.sites}))}));
  return {modes:views.map(v=>v.mode),entries:compact,catalog,witnessFacts:Object.fromEntries(witnessFacts),ranks,native};
}
if (require.main===module) {
  const out=process.argv[2];if(!out) throw Error('Pass a fresh output directory');
  const inventory=fs.readFileSync(path.resolve(__dirname,cfg.source_inventory));
  assert.equal(hash(inventory),cfg.source_inventory_sha256);
  fs.mkdirSync(out,{recursive:true});
  for(const spec of JSON.parse(inventory).projects) {
    const result=run(spec);
    fs.writeFileSync(path.join(out,spec.id+'.json.gz'),zlib.gzipSync(JSON.stringify(result)),{flag:'wx'});
    console.log(spec.id,result.entries.length,result.ranks[0].length);
  }
}
module.exports={build,compare,run,forkMatch};
