'use strict';
const {walk, span, Source, sha, callable} = require('./rules/73-ast.cjs');
const {sourceLines} = require('./rules/181-build.cjs');
const {signature,index} = require('./rules/218-model.cjs');
const {extract} = require('./rules/218-engine.cjs');
function functionIndex(u){
  const contracts=u.tree.nodes.filter(c=>c.nodeType==='ContractDefinition');
  const segments=contracts.flatMap(c=>c.nodes.filter(n=>
    ['FunctionDefinition','ModifierDefinition'].includes(n.nodeType)&&n.body).map(n=>({id:n.id,header:u.lineAt(c),
    line:u.lineAt(n),end:u.location(n).endLine,refs:[...new Set([...walk(n)].map(x=>x.nodeType==='FunctionCall'?
      callable(x):x.nodeType==='ModifierInvocation'?x.modifierName:null).map(x=>x?.referencedDeclaration).filter(i=>i>0))]})));
  const declarations=[];
  function record(node,owner){
    if(node.nodeType!=='FunctionDefinition') return;
    const kind=node.kind||(node.isConstructor?'constructor':node.name?'function':'fallback');
    const [start,end]=span(node);
    const types=node.parameters.parameters.map(p=>p.typeDescriptions.typeString.replace(/ (memory|storage|calldata)( ref| pointer)?/g,''));
    declarations.push({declaring_contract:owner,signature:(node.name||kind)+'('+types.join(',')+')',
      start_byte:start,end_byte:end,start_line:u.lineAt(node),end_line:u.location(node).endLine,
      kind,isConstructor:kind==='constructor',visibility:node.visibility});
  }
  for(const node of u.tree.nodes){
    record(node,null);
    if(node.nodeType==='ContractDefinition') for(const member of node.nodes) record(member,node.name);
  }
  return {segments,declarations};
}
const bounds = {maxFrames:650,maxSteps:26000,maxDepth:12,maxBranches:850};
const questions = require('./config/questions-84.json');
const row = (path,contract,entry,line,evidence,extra={}) => ({path,contract,entry,line,evidence,...extra});
const copy = units=>units.map(u=>({...u}));

function documents(units, anchors, callReferences=false) {
  return [...new Set(anchors.map(([h])=>h))].map(hash=>{
    const u=units.find(v=>v.sha===hash), lines=sourceLines(u.raw.toString());
    const selected=new Set(anchors.filter(([h])=>h===hash).map(x=>x[1]));
    const defs=u.tree.nodes.filter(c=>c.nodeType==='ContractDefinition').flatMap(c=>c.nodes
      .filter(n=>['FunctionDefinition','ModifierDefinition'].includes(n.nodeType)&&n.body).map(n=>({n,c})));
    let frontier=defs.filter(({n})=>[...selected].some(i=>u.location(n).startLine<=i&&i<=u.location(n).endLine));
    const keep=new Set(frontier);
    for(let i=0;i<2;i++){
      const ids=new Set(frontier.flatMap(({n})=>[...walk(n)].map(x=>{
        if(!callReferences) return x.referencedDeclaration;
        const ref=x.nodeType==='FunctionCall'?callable(x):x.nodeType==='ModifierInvocation'?x.modifierName:null;
        return ref?.referencedDeclaration;
      })));
      frontier=defs.filter(d=>ids.has(d.n.id)&&!keep.has(d));
      frontier.forEach(x=>keep.add(x));
    }
    for(const {n,c} of keep){
      selected.add(u.lineAt(c));
      for(let i=u.lineAt(n);i<=u.location(n).endLine;i++) selected.add(i);
    }
    lines.forEach((s,i)=>{if(/^\s*pragma\s+solidity/.test(s)) selected.add(i+1);});
    return {file:hash.slice(0,10),lines:[...selected].sort((a,b)=>a-b).filter(i=>lines[i-1]?.trim())
      .map(i=>i+' '+lines[i-1].trim())};
  });
}

function legacyTask(family,u,line,entry,refs,units){
  const ordered=[...new Map(refs.map(r=>[JSON.stringify(r),r])).values()];
  return {question:questions[family],observations:{entry:[u.sha.slice(0,10),line,entry],
    related_lines:ordered.map(([h,n])=>[h.slice(0,10),n])},documents:documents(units,[[u.sha,line],...ordered],true)};
}

const {pipeline: A1} = require('./rules/211-pipeline.cjs');
function A2(ctx){
  const {baseline,rows,packets,unresolved}=require('./rules/243-build.cjs').build(ctx.project,ctx.sources);
  const {buildTasks,sourceAliases}=require('./rules/116-task-builder.cjs');
  const aliases=sourceAliases(ctx.sources);
  const loc=s=>({path:s.path,startLine:s.startLine,endLine:s.endLine});
  let i=0;
  const out=rows.filter(r=>r.stage==='review').map(({candidate:c})=>{
    let task=packets[i++];
    const {coverage}=task;
    // A relation-count limit can omit call sites even when all their source fits.
    // Keep the original text/item budgets and bound the extra relation metadata.
    if (!ctx.replayFrozen && (coverage.edges.included < coverage.edges.total ||
        coverage.ancestors.included < coverage.ancestors.total) &&
        coverage.edges.total + coverage.ancestors.total <= coverage.limits.maxEvidenceItems) {
      const limits={...coverage.limits,maxEdges:Math.max(coverage.limits.maxEdges,coverage.edges.total),
        maxAncestorsPerEdge:Math.max(coverage.limits.maxAncestorsPerEdge,...c.edges.map(e=>e.ancestors?.length||0))};
      [task]=buildTasks(ctx.sources,{candidates:[c]},{scopeId:ctx.project,...limits});
    }
    const extra={task,source_aliases:aliases};
    if ((!ctx.replayFrozen && task.coverage.incomplete) || !task.entry || task.edges.some(e=>!e.site))
      return row(c.entry.path,c.receiver,c.signature,c.entry.startLine,c,extra);
    const decision={entry:{receiver:task.receiver,signature:task.signature,...loc(task.entry)},
      production_calls:task.edges.map(e=>({caller:e.caller,signature:e.signature,mechanism:e.mechanism,
        resolution:e.resolution,site:loc(e.site)})),context_incomplete:task.coverage.incomplete,
      source_fragments:task.evidence.map(p=>({...loc(p),source:p.source}))};
    return row(c.entry.path,c.receiver,c.signature,c.entry.startLine,c,{...extra,decision});
  });
  return {rows:out,issues:unresolved.map(u=>[u.path,u.caller,u.signature,u.member,u.reason].filter(Boolean).join(' · ')),
    stages:{baseline,rows,unresolved}};
}
function A3(ctx){
  const {aliasViews}=require('./rules/116-source-ast.cjs');
  const sources=ctx.sources.map((s,i)=>({...s,path:'u'+String(i+1).padStart(3,'0')}));
  const views=aliasViews(ctx.sources,sources);
  const aliases=Object.fromEntries(sources.map((s,i)=>[s.path,ctx.sources[i].path]));
  const v1=require('./rules/234-detect.cjs').scan(sources);
  const holder=require('./rules/237-pairs.cjs');
  const out=[], issues=[];
  const graph=require('./rules/146-graph.cjs').indexSources(views);
  const bundle={units:sources,origins:sources.map(s=>s.path)};
  const data={index:graph,bundle,lines:new Map(sources.map(u=>[u.path,u.text.split('\n')]))};
  for(const {result} of v1) for(const p of result.pairs){
    const pair={...p,contract:result.contract};
    const base=require('./rules/207-packets.cjs').packet(pair,graph,bundle);
    const task=require('./rules/210-packets.cjs').extend(base,pair,data).state;
    out.push(row(aliases[p.locations.a[0]],result.contract,p.a,p.locations.a[1],
      {branch:'v1',pair:p},{task,source_aliases:aliases}));
  }
  if(views.some(v=>v.mode!=='typed')){
    issues.push('持有人策略需要完整类型 AST');
    return {rows:out,issues,branches:{v1:'analyzed',holder_policy:'requires_typed_ast'},
      stages:{v1,holder:{status:'unsupported'}}};
  }
  const groups=require('./rules/236-select.cjs').select(sources).map((g,i)=>({...g,v1:v1[i].seed}));
  const anchors=groups.some(g=>g.entries.some(e=>e.witnesses.length))
    ? holder.analyze(sources,groups) : groups.map(g=>({contract:g.contract,entries:[]}));
  const policy=anchors.some(g=>g.entries.length) ? holder.analyze(sources,groups,anchors) : [];
  const packets=require('./rules/239-task_builder.cjs').build(sources,policy);
  let i=0;
  for(const group of policy) for(const t of group.tasks){
    out.push(row(aliases[t.location.unit],group.contract,t.a,t.location.line,
      {branch:'holder_policy',references:t.references},{task:packets[i++],source_aliases:aliases}));
  }
  return {rows:out,issues,branches:{v1:'analyzed',holder_policy:'analyzed'},
    stages:{v1,holder:{status:'ok',groups,anchors,policy}}};
}
function B2({units,project,replayFrozen}){
  const {scope,effectiveHosts}=require('./rules/role-scope.cjs');
  const scoped=scope(units,project).sort((a,b)=>a.sha.localeCompare(b.sha));
  const {hits}=require('./rules/75-detector.cjs').analyzeProject(scoped,null,replayFrozen ? null : effectiveHosts);
  const grouped=new Map();
  for(const h of hits.filter(h=>h.status==='review')){
    const k=JSON.stringify([h.entryContract,h.implementationHash,h.entryHostLocation]);
    if(!grouped.has(k)) grouped.set(k,[]);
    grouped.get(k).push(h);
  }
  return [...grouped.values()].flatMap(hs=>{
    hs.sort((a,b)=>a.entrySource.localeCompare(b.entrySource)||a.entryLine-b.entryLine);
    const h=hs[0], u=units.find(u=>u.sha===h.entrySource);
    const refs=hs.flatMap(x=>[[x.writeSource,x.writeLine],x.guardUse.condition.slice(0,2),x.guardUse.effect.slice(0,2)]);
    if(h.entryHostLocation) refs.push(h.entryHostLocation);
    const task=legacyTask('role',u,h.entryLine,h.entryName,refs,units);
    return [...new Map(hs.map(x=>[JSON.stringify([x.entrySource,x.entryLine,x.entryName]),x])).values()].map(x=>{
      const source=units.find(v=>v.sha===x.entrySource);
      return row(source.path,x.entryContract,x.entryName,x.entryLine,hs,
        {task,source_mode:source.mode,source_sha256:x.entrySource});
    });
  });
}
const {pipeline: B3} = require('./rules/206-pipeline.cjs');
function C1({units,sources,solc,forward,project,python,forwardScope}){
  if (python && !forward.paths && !forward.error) {
    const runtime=require('./runtime-scope.cjs'), index=runtime.declarations(units);
    const entries={}, structs={};
    const ids=new Map(units.flatMap(u=>[...u.ids]));
    for(const u of units) structs[u.path]=runtime.structTypes(u,ids);
    for(const host of runtime.hosts(index)){
      for(const entry of runtime.publicFunctions(index.lineage(host))){
        const table=entries[entry.view.path]??={};
        (table[span(entry.node)[0]]??=[]).push({contract:host.node.name,path:host.view.path,line:host.view.lineAt(host.node)});
      }
    }
    const process=require('node:child_process').spawnSync(python,['-m','scanner.forward'],{
      cwd:require('node:path').resolve(__dirname,'..'),encoding:'utf8',maxBuffer:128*1024*1024,
      input:JSON.stringify({files:sources,scope:forwardScope,entries,structs})});
    if(process.status!==0) throw Error(process.error?.message || process.stderr.slice(-500) || 'C1 源码读取失败');
    forward={paths:JSON.parse(process.stdout)};
  }
  if(forward.error) throw Error(forward.error);
  const views=new Map(), byId=new Map(), byFile=new Map();
  for(const u of units){
    const ctx=new Source(u.raw.toString(),u.tree,u.sha,u.version);
    views.set(u.sha,ctx);
    for(const [id,n] of ctx.byId) byId.set(id,n);
    byFile.set(u.tree.src.split(':')[2],u);
  }
  for(const ctx of views.values()){
    ctx.byId=byId;
    const unit=n=>byFile.get(n.src.split(':')[2]);
    ctx.literal=n=>unit(n).text(n);
    ctx.ref=n=>({sha:unit(n).sha,byte:span(n)[0],length:span(n)[1]-span(n)[0],line:unit(n).lineAt(n)});
  }
  const budget={...require('./config/solver-74.json'),...require('./config/solver-limits.json').C1}, groups=new Map();
  for(const r of forward.paths){
    if(!units.some(u=>u.path===r.path)) continue;
    const w=r.witness, frames=w.call_path;
    let proof;
    try{
      const spots=frames.map((f,i)=>views.get(f.source_sha256).locate(f,i===frames.length-1));
      proof=require('./rules/71-run.cjs').evaluate(spots,budget);
    }catch(e){proof={status:'unknown',reason:e.message};}
    if(proof.status==='conditional'||proof.status==='unknown'){
      const key=JSON.stringify([r.path,r.contract,r.entry,r.line]);
      if(!groups.has(key)) groups.set(key,{entry:r,paths:[],refs:[]});
      const group=groups.get(key);
      group.paths.push({id:r.id,witness:w,proof,...(r.runtime_host ? {runtime_host:r.runtime_host} : {})});
      if(proof.status==='conditional')
        group.refs.push(...[...frames,w.call].map(f=>[f.source_sha256,f.line]));
      if(proof.status==='conditional' && r.runtime_host)
        group.refs.push([units.find(u=>u.path===r.runtime_host.path).sha,r.runtime_host.line]);
    }
  }
  const documentHashes=new Set([...groups.values()].flatMap(group=>group.refs.map(([hash])=>hash)));
  const documents=units.map(unit=>{
    if(!documentHashes.has(unit.sha)||!solc||!unit.tree.nodes.some(n=>n.nodeType==='ImportDirective')) return unit;
    // The review packet uses the standalone source slice. The reachability proof
    // keeps the already compiled transitive declarations above.
    const source=sources.find(s=>s.path===unit.path);
    return require('./compiler.cjs').syntax(source,solc)?.units[0] || unit;
  });
  return [...groups.values()].map(({entry:r,paths,refs})=>{
    const unit=units.find(u=>u.path===r.path);
    return row(r.path,r.contract,r.entry,r.line,{paths},
      {candidate:r.candidate,...(refs.length ? {task:legacyTask('forward',unit,r.line,r.entry,refs,documents)} :
        {disposition:'unresolved_smt'})});
  });
}
function C2({units}){
  const out=[];
  for(const u of units){
    const context=require('./rules/identity-evidence.cjs').context(u);
    const collected=new Map(), key=(c,f,l)=>JSON.stringify([c,f,l]);
    for(const e of require('./rules/77-detector.cjs').analyze(u)){
      const calls=e.calls.filter(c=>!c.gated&&c.evidence.length);
      if(calls.length) collected.set(key(e.contract,e.name,e.line),{local:calls});
    }
    for(const e of require('./rules/77-flows.cjs').analyze(u).entries){
      const k=key(e.contract,e.entry,e.line);
      collected.set(k,{...collected.get(k),traces:e.traces});
    }
    for(const [k,v] of collected){
      const [contract,entry,line]=JSON.parse(k);
      if(u.dependency_only.some(s=>line>=s.start_line&&line<=s.end_line)) continue;
      const relations=require('./rules/88-build.cjs').relations(u,k,line,v);
      const refs=context.anchors(line,v);
      const base=legacyTask('identity',u,line,entry,refs,units);
      const modifiers=context.modifiers(entry,line,base.documents);
      const reviewScope=context.reviewScope(entry,line,modifiers,relations);
      out.push(row(u.path,contract,entry,line,{...v,relations,modifiers,review_scope:reviewScope},
        {task:{entry:base.observations.entry,documents:base.documents,modifier_context:reviewScope.length?modifiers:[]}}));
    }
  }
  return out;
}
function D1({views,project}){
  const r=require('./rules/138-detector.cjs').detect(views);
  const source_aliases=Object.fromEntries(views.map((v,i)=>['unit'+(i+1),v.path]));
  const rows=r.candidates.map(c=>{
    const {origin,packet}=require('./rules/135-build.cjs').packet(c,r,views,{project_id:project});
    return row(origin.path,origin.contract,origin.declaration,origin.start,origin,{task:packet,source_aliases});
  });
  return {rows,checks:r.counts,issues:r.counts.unknown ? [r.counts.unknown+' 处检查的 SMT 结果为 unknown'] : []};
}
function economicHosts(unit,sources){
  if(!sources.find(s=>s.path===unit.path)?.contracts) return unit.businessTargets;
  return unit.tree.nodes.filter(c=>c.nodeType==='ContractDefinition'&&c.contractKind==='contract'&&unit.production(c)).map(c=>c.name);
}
function economics(ctx,ids){
  const units=ctx.units, m=index(units), result=[], errors=[];
  const scoped=units.map(u=>[u,economicHosts(u,ctx.sources)]);
  for(const [u,hosts] of scoped) for(const host of u.tree.nodes.filter(c=>hosts.includes(c.name))){
    const methods=new Map();
    for(const base of m.bases(host)) for(const fn of base.nodes){
      if(fn.nodeType!=='FunctionDefinition'||!fn.body||!fn.name||fn.isConstructor||fn.kind==='constructor') continue;
      if(!methods.has(signature(fn))) methods.set(signature(fn),fn);
    }
    const profile=ids.includes('E1')?require('./rules/220-extract.cjs').ledgerProfile(u,host.name,units):null;
    for(const [sig,fn] of methods){
      if(!['public','external'].includes(fn.visibility)||['pure','view'].includes(fn.stateMutability)) continue;
      try{
        const ir=extract(units,{contract:host.name,function:fn.name,signature:sig,declaring_contract:m.owners.get(fn.id).name,
          source_sha256:u.sha},bounds);
        const extended=ids.includes('E2')&&(ir.effects.some(e=>e.kind==='low_level_call'&&e.method==='call')||
          ir.unresolved.some(r=>r.reason==='inline_assembly_not_fully_modeled'))?
          require('./rules/250-encoded-pull.cjs').addEncodedPulls(ir,units):ir;
        const debit=profile?.fungible && ir.effects.some(e=>e.kind==='state_write');
        const pull=ids.includes('E2')&&extended.effects.some(e=>e.kind==='asset_transfer_intent'&&e.family==='erc20'&&
          e.from?.origins?.some(s=>s.startsWith('parameter:')));
        if(debit||pull) result.push({path:m.source(fn).path,contract:host.name,entry:sig,line:m.source(fn).lineAt(fn),
          ...(debit&&{debit:{...ir,debit_profile:profile}}),...(pull&&{order:extended})});
        if(ir.bounds.truncated) errors.push(host.name+'.'+sig+' 达到 IR 上限');
      }catch(e){errors.push(host.name+'.'+sig+' '+e.message);}
    }
  }
  return {result,errors};
}
function E3({units,version,sources}){
  const siblings=units.map(u=>{
    const production=economicHosts(u,sources);
    return [production,require('./rules/247-detector.cjs').analyze({
      sha:u.sha,version,production,target_scope:u.target_scope},true,units)];
  });
  const docs=Object.assign({},...siblings.map(([,r])=>r.fragments||{}));
  const out=[];
  for(const [,summary] of siblings) for(const e of summary.candidates){
    const fragments=new Set(e.docs), compatible=[];
    for(const effect of e.effects.filter(e=>['external_issuance','share_deposit'].includes(e.kind))){
      const receiver=(effect.receiver_type||'').replace(/^contract /,'');
      for(const [hosts,r] of siblings) for(const impl of r.implementations?.[effect.signature]||[]){
        if(hosts.includes(receiver)&&receiver!==impl.host) continue;
        compatible.push({at:effect.line,host:impl.host,documents:impl.docs});
        impl.docs.forEach(k=>fragments.add(k));
      }
    }
    const declaration=units.find(u=>u.sha.startsWith(docs[e.docs[0]].unit));
    out.push(row(declaration.path,e.host,e.signature,e.line,
      {...e,compatible,fragments:Object.fromEntries([...fragments].map(k=>[k,docs[k]]))}));
  }
  return out;
}
module.exports={A1,A2,A3,B2,B3,C1,C2,D1,E3,economics,documents,functionIndex};
