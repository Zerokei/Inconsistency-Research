'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {callerContext,indexSources,summarize,params} = require('../146-chiral-path-retrieval/graph.cjs');
const {walk} = require('../73-smt-path-feasibility/ast.cjs');

const loc = m => ({unit:m.loc.path,start:m.loc.startLine,end:m.loc.endLine});
const method = m => ({contract:m.owner.node.name,method:m.sig,...loc(m)});
function* locations(x) {
  if (!x || typeof x!=='object') return;
  if (x.unit && x.method && Number.isInteger(x.line)) yield x;
  else for (const child of Object.values(x)) yield* locations(child);
}
function firstDoc(lines,line) {
  let i=line-2;
  if (/^\s*\/\/\//.test(lines[i]||'')) {
    while (i>=0 && /^\s*\/\/\//.test(lines[i])) i--;
    return i+2;
  }
  if (/\*\/\s*$/.test(lines[i]||'')) {
    while (i>=0 && /^\s*\*/.test(lines[i])) i--;
    if (/^\s*\/\*\*/.test(lines[i]||'')) return i+1;
  }
  return line;
}

function packet(ctx,source,task) {
  const methods=ctx.chain.flatMap(c=>c.methods).filter(m=>m.node.body);
  const fields=ctx.chain.flatMap(c=>[...c.fields.values()]);
  function resolve(at) {
    const matches=methods.filter(m=>m.owner.node.name===at.contract && m.sig===at.method &&
      m.loc.path===at.unit && m.loc.startLine<=at.line && at.line<=m.loc.endLine);
    assert.equal(matches.length,1,'ambiguous or missing anchor '+JSON.stringify(at));
    return matches[0];
  }
  const facts=new Map();
  function summary(m) {
    if (!facts.has(m.key)) facts.set(m.key,summarize(ctx,m,new Map()));
    return facts.get(m.key);
  }
  const refs=task.references.map(r=>{
    const m=resolve(r.location), names=new Set(params(m.node).map(p=>p.name));
    const byArgument=r.evidence.some(e=>names.has(e.subject));
    const hops=Math.min(...r.evidence.map(e=>e.write_path.length));
    return {r,m,byArgument,hops};
  }).sort((a,b)=>Number(b.byArgument)-Number(a.byArgument)||a.hops-b.hops||a.m.key.localeCompare(b.m.key));
  assert.ok(refs.length);
  const witness=task.witness, essential=new Map();
  for (const at of locations(task)) {
    const m=resolve(at);
    essential.set(m.key,m);
  }
  const selected=new Map(), included=new Set(), limits=[];
  function include(node,mandatory=false) {
    if (included.has(node.key)) return;
    const {unit,start,end}=loc(node), lines=source.get(unit);
    assert.ok(lines && end<=lines.length);
    const first=firstDoc(lines,start), numbers=selected.get(unit)||new Set();
    let extra=0;
    for(let i=first;i<=end;i++) if(!numbers.has(i)) extra++;
    const size=[...selected.values()].reduce((sum,row)=>sum+row.size,0);
    if (!mandatory && size+extra>600) {limits.push({omitted:node.sig||node.node.name,...loc(node)});return;}
    for(let i=first;i<=end;i++) numbers.add(i);
    selected.set(unit,numbers);
    included.add(node.key);
  }
  for (const m of essential.values()) include(m,true);
  const policy=resolve(witness.policy_lookup);
  const state=new Set();
  for (const n of walk(policy.node.body)) {
    const d=ctx.index.ref(policy.view,n.referencedDeclaration);
    if (d?.node.stateVariable && !d.node.constant) state.add(d.key);
  }
  const policyArgs=new Set(witness.policy_identity.split('|').slice(1));
  for (const field of fields) if (state.has(field.key)||policyArgs.has(field.key)||
      field.key===task.declaration||field.key===task.ownership?.slot) include(field,true);

  const writers=new Set(methods.filter(m=>summary(m).buckets.some(b=>
    [...b.f.write].some(k=>state.has(k.split('/').at(-1))))));
  const lifecycle=methods.filter(m=>writers.has(m) || summary(m).edges.some(e=>writers.has(e.callee)) ||
    [...walk(m.node.body)].some(n=>policyArgs.has(ctx.index.ref(m.view,n.referencedDeclaration)?.key)));
  // Direct calls and modifiers of witnessed frames reveal outer guards, getters, policy lookups and effects.
  const direct=[];
  for (const m of essential.values()) for (const edge of summary(m).edges) direct.push(edge.callee);
  for (const m of direct) include(m);
  for (const m of lifecycle) include(m);
  for (const m of [...direct,...lifecycle]) {
    if (!included.has(m.key)||!ctx.chain.includes(m.owner)) continue;
    for (const edge of summary(m).edges) include(edge.callee);
  }
  const support=refs.map(({r,m})=>({entry:method(m),paths:r.evidence.map(e=>({
    record:e.record,key:e.record_key,holder:e.holder,checkedSubject:e.subject,guard:e.guard_at,
    write:e.write,chain:e.write_path,bindings:e.bindings,ownership:e.ownership}))}));
  return {contract:ctx.runtime.node.name,entry:method(resolve(task.location)),reference:method(refs[0].m),
    observations:[{predicate:witness.policy,argumentsOnA:witness.policy_arguments,
      requiredValue:witness.required_value,record:witness.record,keyRole:task.key_role,
      holderOnA:witness.holder,checkedSubjectsOnA:witness.checked_subjects,operation:witness.effect,
      grantWhenNonzero:witness.grant_when_nonzero??null,delegation:witness.delegation}],
    traces:{A:{chain:witness.write_path,write:witness.write,policy:witness.policy_at,lookup:witness.policy_lookup,
      delegationRead:witness.delegation_at,delegationGuard:witness.delegation_guard,ownership:task.ownership},
      B:support},contextLimits:limits,
    documents:[...selected.entries()].map(([unit,numbers])=>({unit,lines:[...numbers].sort((a,b)=>a-b)
      .map(i=>i+' '+source.get(unit)[i-1])}))};
}

function build(units,groups) {
  const {views,unresolved}=parseSources(units);
  assert.ok(!unresolved.length && views.every(v=>v.mode==='typed'),'complete typed AST required');
  const index=indexSources(views),source=new Map(units.map(u=>[u.path,u.text.split('\n')]));
  return groups.flatMap(group=>group.tasks.map(task=>{
    const roots=index.roots.filter(r=>r.node.name===group.contract && r.view.production(r.node) &&
      callerContext(r,index).entries.get(task.a)?.loc.path===task.location.unit &&
      callerContext(r,index).entries.get(task.a)?.loc.startLine===task.location.line);
    assert.equal(roots.length,1);
    return packet(callerContext(roots[0],index),source,task);
  }));
}
if (require.main===module) {
  const {units,groups}=JSON.parse(fs.readFileSync(0,'utf8'));
  process.stdout.write(JSON.stringify(build(units,groups)));
}
module.exports={build};
