'use strict';
const fs=require('node:fs');
const compiler=require('./compiler.cjs');
const {syntax}=compiler;
const rules=require('./detectors.cjs');
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const solc=require(input.compiler||'solc');
const versions=solc.version();
const results=Object.fromEntries(input.detectors.map(id=>[id,{rows:[],issues:[]}]));
const graphFamilies = new Set(input.graph_families || []);
const graphGroups = [];
const compile = (sources,settings,solc) => compiler.compile(sources,settings,solc,graphFamilies.size > 0);
const diagnostics=[], compiled=new Set(), functions={}, primaryModes=new Map();
const pairDetectors=input.detectors.filter(id=>['A1','A2','A3','D1'].includes(id));
const otherDetectors=input.detectors.filter(id=>!pairDetectors.includes(id));
const stateKey = row => JSON.stringify([row.path,row.contract,row.line,row.entry.split('(')[0]]);
const stateContexts = new Map((input.instance_contexts || []).map(({anchor,context})=>[stateKey(anchor),context]));
const instanceContext = row => typeof row.entry === 'string' ? stateContexts.get(stateKey(row)) : undefined;
function evidenceRows(id,run,views) {
  const rows=Array.isArray(run)?run:run.rows;
  if (input.replay_frozen || !['A1','C1'].includes(id)) return rows;
  return require('./downstream.cjs').enrich(id,rows,views,input.downstream_states ||
    (id==='C1' && input.lookup_states) || [],new Set(input.evidence_sources || input.sources.map(s=>s.path)));
}
function run(ctx,selection=otherDetectors){
  if(input.pair_scope_id) ctx.project=input.pair_scope_id;
  for(const u of ctx.units){
    compiled.add(u.path);
    primaryModes.set(u.path,{mode:u.mode,version:u.version});
    functions[u.sha]=rules.functionIndex(u);
  }
  if (ctx.units.some(u => u.mode === 'legacy_ast')) {
    for (const id of selection)
      results[id].issues.push('原编译器提供旧 AST，当前规则所需的完整声明引用不可用');
    return;
  }
  if(!ctx.units.some(u=>u.businessTargets.length||ctx.sources.find(s=>s.path===u.path).role==='production')) return;
  if (selection.some(id=>graphFamilies.has(id))) {
    const ids=selection.filter(id=>graphFamilies.has(id));
    try {
      const filename='group-'+graphGroups.length+'.json';
      const data=require('./static_frontend.cjs').build(ctx);
      fs.writeFileSync(require('node:path').join(input.graph_dir,filename),JSON.stringify(data));
      graphGroups.push(filename);
    } catch (e) { for (const id of ids) results[id].issues.push(e.message); }
    selection=selection.filter(id=>!graphFamilies.has(id));
  }
  const ids=selection.filter(d=>d==='E1'||d==='E2');
  if(ids.length){
    try{
      const {result,errors}=rules.economics(ctx,ids);
      for(const id of ids){
        for(const {path,contract,entry,line,debit,order} of result){
          const ir=id==='E1'?debit:order;
          if(ir) results[id].rows.push({path,contract,entry,line,ir});
        }
        results[id].issues.push(...errors);
      }
    }catch(e){for(const id of ids) results[id].issues.push(e.message);}
  }
  for(const id of selection.filter(id=>!ids.includes(id))){
    try{
      const run=rules[id]({...ctx,solc,forward:input.forward,python:input.python,instanceContext,
        forwardScope:input.pair_scope_id,replayFrozen:input.replay_frozen,
        ...(id==='B3' && {auditConfigSha:input.b3_audit_config_sha256})});
      results[id].rows.push(...evidenceRows(id,run,ctx.views));
      if(run.issues) results[id].issues.push(...run.issues);
    }
    catch(e){results[id].issues.push(e.message);}
  }
}
const all=otherDetectors.length ? compile(input.sources,input.settings,solc) : null;
if(all && !all.errors) run(all);
else if(all){
  const roleUnits=[];
  const keepRole=otherDetectors.includes('B2');
  function addRoleUnits(ctx, compilation) {
    if(!keepRole) return;
    if(ctx.units.some(u=>u.mode==='legacy_ast'))
      results.B2.issues.push('原编译器的旧 AST 缺少 B2 需要的完整声明引用');
    roleUnits.push(...ctx.units.filter(u=>u.mode!=='legacy_ast').map(u=>({...u,role_compilation:compilation})));
  }
  // Compile each production entry together with its exact transitive imported sources.
  // A disconnected, invalid file should not erase evidence from another compilation.
  const seen=new Set();
  for(const group of input.components){
    let sources=input.sources.filter(s=>group.includes(s.path));
    const ctx=input.components.length===1?all:compile(sources,input.settings,solc);
    if(ctx.errors){
      // A broken sibling can share a dependency with an otherwise complete
      // production target. Rebuild healthy import closures as one compilation
      // so that every declaration ID in the recovered evidence has one origin.
      if(input.imports && !input.replay_frozen){
        const recovered=healthyProject(sources);
        if(recovered){
          addRoleUnits(recovered,JSON.stringify(recovered.sources.map(s=>s.path)));
          run(recovered,otherDetectors.filter(id=>id!=='B2'));
          const typed=new Set(recovered.sources.map(s=>s.path));
          sources=sources.filter(s=>!typed.has(s.path));
        }
      }
      diagnostics.push({files:group,errors:ctx.errors});
      const eligible=input.detectors.filter(id=>id==='C2' && !graphFamilies.has(id));
      if(eligible.length||keepRole) for(const src of sources.filter(s=>keepRole||s.role==='production')){
        const partial=syntax(src,solc);
        if(partial){
          primaryModes.set(src.path,{mode:'syntax',version:partial.version});
          if(input.pair_scope_id) partial.project=input.pair_scope_id;
          if(keepRole) roleUnits.push(...partial.units.map(u=>({...u,role_compilation:null})));
          for(const id of src.role==='production'?eligible:[]){
            try{for(const row of rules[id](partial)) results[id].rows.push({...row,source_mode:partial.units[0].mode});}
            catch(e){results[id].issues.push(src.path+' '+e.message);}
          }
        }
      }
    }else if(!seen.has(group.join('\n'))){
      addRoleUnits(ctx,group.join('\n'));
      run(ctx,otherDetectors.filter(id=>id!=='B2'));
      seen.add(group.join('\n'));
    }
  }
  if(keepRole&&roleUnits.length){
    const project=input.pair_scope_id??require('./rules/73-ast.cjs').sha(JSON.stringify(input.sources.map(s=>[s.path,s.sha256])));
    try{results.B2.rows.push(...rules.B2({units:roleUnits,sources:input.sources,project,replayFrozen:input.replay_frozen}));}
    catch(e){results.B2.issues.push(e.message);}
  }
  if(!diagnostics.length) diagnostics.push({files:[],errors:all.errors});
}
function healthyProject(sources){
  const available=new Map(sources.map(s=>[s.path,s]));
  const good=new Set(), tested=new Set();
  let last;
  for(const root of sources.filter(s=>s.role==='production')){
    if(good.has(root.path)) continue;
    const queue=[root.path], closure=new Set();
    while(queue.length){
      const path=queue.pop();
      if(closure.has(path) || !available.has(path)) continue;
      closure.add(path);
      queue.push(...input.imports[path]);
    }
    const keys=[...closure].sort(), key=JSON.stringify(keys);
    if(closure.size===available.size || tested.has(key)) continue;
    tested.add(key);
    const ctx=compile(keys.map(k=>available.get(k)),input.settings,solc);
    if(ctx.errors) continue;
    last=ctx;
    for(const path of keys) good.add(path);
  }
  if(!last || last.sources.length===good.size) return last;
  const joint=compile(sources.filter(s=>good.has(s.path)),input.settings,solc);
  return joint.errors ? null : joint;
}
let pairFrontend;
if(pairDetectors.length){
  const compilers=[require('solc'),solc,...(input.pair_compilers||[])];
  const preferred=input.compiler && !input.pair_compilers?.length ? versions.split('+')[0] : undefined;
  const {views,unresolved}=require('./rules/116-source-ast.cjs').pairViews(input.sources,compilers,input.settings,preferred,
    !input.replay_frozen && pairDetectors.includes('D1'));
  for (const view of views) view.runtimeScope=!input.replay_frozen;
  pairFrontend=[...views.map(v=>({path:v.path,mode:v.mode,version:v.parserVersion})),
    ...unresolved.map(v=>({path:v.path,mode:'unavailable',reason:v.reason}))];
  const project=input.pair_scope_id ?? require('./rules/73-ast.cjs').sha(JSON.stringify(input.sources.map(s=>[s.path,s.sha256])));
  for(const view of views) if(view.mode==='typed') compiled.add(view.path);
  for(const id of pairDetectors){
    try{
      const run=rules[id]({sources:input.sources,views,project,replayFrozen:input.replay_frozen,instanceContext});
      results[id].rows.push(...evidenceRows(id,run,views));
      results[id].issues.push(...(run.issues||[]));
      if(run.branches) results[id].branches=Object.fromEntries(Object.entries(run.branches).map(([key,status])=>
        [key,unresolved.length && status==='analyzed' ? 'partial_sources' : status]));
      if(run.checks) results[id].checks=run.checks;
      results[id].issues.push(...unresolved.map(f=>f.path+' '+f.reason));
      if(id==='A1') results[id].issues.push(...views.filter(v=>v.mode!=='typed').map(v=>v.path+' 缺少类型 AST'));
      if(input.pair_stage_details) results[id].static_stages=run.stages;
    }catch(e){results[id].issues.push(e.message);}
  }
}
const primaryFrontend=all ? input.sources.map(s=>({path:s.path,...(primaryModes.get(s.path)||{mode:'unavailable',version:null})})) : [];
if (stateContexts.size) {
  for (const stage of Object.values(results)) {
    for (const row of stage.rows) {
      const context = instanceContext(row);
      if (context) row.instance_state = context;
    }
  }
}
process.stdout.write(JSON.stringify({compiler:versions,graph_groups:graphGroups,compiled:[...compiled].sort(),diagnostics,functions,results,
  pair_frontend:pairFrontend,primary_frontend:primaryFrontend}));
