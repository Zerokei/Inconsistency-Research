'use strict';

const {scanContract} = require('./208-scan.cjs');
const {project} = require('./209-fragments.cjs');
const {documents} = require('./211-contexts.cjs');
const {substep: question} = require('../config/questions-84.json');

function pipeline({views,replayFrozen=true}) {
  const typed = views.filter(v => v.mode==='typed');
  const groups = new Map();
  for (const view of typed) {
    for (const contract of view.tree.nodes.filter(c =>
      c.nodeType==='ContractDefinition' && c.contractKind==='contract' && view.production(c) &&
      (replayFrozen || (!c.abstract && c.fullyImplemented!==false)))) {
      for (const candidate of scanContract(view,contract,!replayFrozen).candidates) {
        const key = JSON.stringify([contract.name,candidate.body_sha256]);
        if (!groups.has(key)) groups.set(key,[]);
        groups.get(key).push({view, candidate, select:{...candidate,key,contract:contract.name,path:view.path}});
      }
    }
  }
  const rows = [];
  for (const group of groups.values()) {
    group.sort((a,b) => a.view.sha.localeCompare(b.view.sha) || a.candidate.line-b.candidate.line ||
      a.view.path.localeCompare(b.view.path));
    const contexts = [], fragments = [], refs = new Map(), sourceLines = new Map();
    const contextSeen = new Set(), fragmentIds = new Map();
    for (const {view,candidate,select} of group) {
      const [{key,path,definitions,...context}] = project([view],[select]);
      const serialized = JSON.stringify({...context,definitions});
      if (!contextSeen.has(serialized)) {
        contextSeen.add(serialized);
        const fragment_indices = definitions.map(block => {
          const id = JSON.stringify(block);
          if (!fragmentIds.has(id)) {
            fragmentIds.set(id,fragments.length);
            fragments.push(block);
          }
          return fragmentIds.get(id);
        });
        contexts.push({...context,fragment_indices});
      }
      for (const p of candidate.parents) refs.set(`${view.sha}:${p.line}`,[view.sha.slice(0,10),p.line]);
      const lines = documents([view],[{...select,unit:view.sha,fragments:definitions}])[key][view.sha];
      if (!sourceLines.has(view.sha)) sourceLines.set(view.sha,new Map());
      for (const [n,s] of lines) sourceLines.get(view.sha).set(n,s);
    }
    const [{view,candidate,select}] = group;
    const decision = {contract:select.contract,child:candidate.name,contexts,fragments,
      scope:'Registered source excerpts; two levels of same-source declaration references. Other implementations, readers and dynamic bindings may be absent.'};
    const task = {question,observations:{entry:[view.sha.slice(0,10),candidate.line,candidate.name],related_lines:[...refs.values()]},
      documents:[...sourceLines.keys()].sort().map(h => ({file:h.slice(0,10),lines:[...sourceLines.get(h)].sort((a,b)=>a[0]-b[0])
        .map(([n,s])=>n+' '+s)}))};
    for (const member of group) rows.push({path:member.view.path,contract:select.contract,
      entry:member.candidate.name,line:member.candidate.line,evidence:member.candidate,decision,task});
  }
  if(replayFrozen) return rows;
  const inherited=require('./runtime-substeps.cjs').inheritedSubsteps(typed);
  const key=r=>JSON.stringify([r.path,r.contract,r.entry,r.line]);
  const byKey=new Map(rows.map(r=>[key(r),r]));
  for(const r of inherited) byKey.set(key(r),r);
  return [...byKey.values()];
}

module.exports = {pipeline};
