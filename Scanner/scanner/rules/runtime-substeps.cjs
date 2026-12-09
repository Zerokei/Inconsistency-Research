'use strict';

const runtime=require('../runtime-scope.cjs');
const {walk,sha,span}=require('./73-ast.cjs');
const {isMutableEntry,localCall}=require('./208-scan.cjs');
const {fragment}=require('./209-fragments.cjs');
const {sourceLines}=require('./211-contexts.cjs');
const question=require('../config/questions-84.json').substep;

// Follow the same A1 call forms through the concrete host's linearization.
// Build-local solc IDs must be translated to a source location at every edge.
function inheritedSubsteps(views) {
  const index=runtime.declarations(views), rows=[];
  for(const host of runtime.hosts(index)) {
    const chain=index.lineage(host);
    if(chain.length<2) continue;
    const key=m=>runtime.locationKey(m.view.location(m.node));
    const members=new Map(), overrides=new Map();
    for(const owner of chain) for(const node of owner.node.nodes) {
      if(!['FunctionDefinition','ModifierDefinition'].includes(node.nodeType)) continue;
      const m={node,view:owner.view,owner};
      members.set(key(m),m);
      for(const id of [...(node.baseFunctions||[]),...(node.baseModifiers||[]),node.superFunction]){
        const parent=index.ref(owner.view,id);
        if(parent && !overrides.has(key(parent))) overrides.set(key(parent),m);
      }
    }
    const entries=new Set(runtime.publicFunctions(chain).filter(m=>isMutableEntry(m.node,m.owner.node.name))
      .map(m=>members.get(key(m))));
    const edges=new Map();
    function calls(m) {
      if(edges.has(m)) return edges.get(m);
      const found=new Set();
      for(const n of walk(m.node)) {
        const call=localCall(n);
        if(!call) continue;
        let next=index.ref(m.view,call.target.referencedDeclaration);
        if(!next || !members.has(key(next))) continue;
        next=members.get(key(next));
        while(overrides.has(key(next))) next=overrides.get(key(next));
        if(next.node.body) found.add(next);
      }
      edges.set(m,[...found]);
      return edges.get(m);
    }
    const candidates=new Map();
    for(const parent of entries){
      const previous=new Map([[parent,null]]), queue=[parent];
      for(let i=0;i<queue.length;i++) for(const next of calls(queue[i])){
        if(previous.has(next)) continue;
        queue.push(next);
        previous.set(next,queue[i]);
        if(!entries.has(next)) continue;
        const path=[];
        for(let m=next;m;m=previous.get(m)) path.unshift(m);
        if(!candidates.has(next)) candidates.set(next,[]);
        candidates.get(next).push(path);
      }
    }
    for(const [child,paths] of candidates) if(paths.some(path=>path.some(m=>m.owner!==host)))
      rows.push(packet(host,child,paths,calls));
  }
  return rows;
}

function packet(host,child,paths,calls){
  const selected=new Set(paths.flat());
  let frontier=[...selected];
  for(let depth=0;depth<2;depth++){
    const next=[];
    for(const m of frontier) for(const child of calls(m)) if(!selected.has(child)){
      selected.add(child); next.push(child);
    }
    frontier=next;
  }
  const members=[...selected];
  const ref=m=>[m.view.sha.slice(0,10),m.view.location(m.node).startLine];
  const fragments=members.map(m=>({...fragment(m.view,m.owner.node.name,m.node),file:m.view.sha.slice(0,10)}));
  const table=new Map(), sources=new Map();
  function include(m,headerOnly){
    const {startLine,endLine}=m.view.location(m.node);
    if(!sources.has(m.view)) sources.set(m.view,sourceLines(m.view));
    const lines=sources.get(m.view);
    if(!table.has(m.view.sha)) table.set(m.view.sha,new Map());
    for(let n=startLine;n<=(headerOnly?startLine:endLine);n++) if(lines[n-1].trim()) table.get(m.view.sha).set(n,lines[n-1].trim());
  }
  include(host,true);
  for(const m of members) include(m,false);
  const parents=paths.map(p=>({name:p[0].node.name,file:p[0].view.path,line:ref(p[0])[1]}));
  const name=child.node.name, line=ref(child)[1], key=host.node.name;
  return {path:child.view.path,contract:key,entry:name,line,
    evidence:{name,line,parents,body_sha256:sha(child.view.raw.subarray(...span(child.node))),
      runtime_host:{path:host.view.path,line:ref(host)[1],contract:key},declaration:child.owner.node.name},
    decision:{contract:key,child:name,contexts:[{unit:child.view.sha,line,parents:paths.map(p=>[p[0].node.name,...ref(p[0])]),
      fragment_indices:members.map((_,i)=>i)}],fragments,scope:'Compiler-resolved calls on the same concrete host; one source path per parent.'},
    task:{question,observations:{entry:[...ref(child),name],related_lines:[ref(host),...members.filter(m=>m!==child).map(ref)]},
      documents:[...table].map(([h,lines])=>({file:h.slice(0,10),lines:[...lines].sort((a,b)=>a[0]-b[0]).map(([n,s])=>n+' '+s)}))}};
}

module.exports={inheritedSubsteps};
