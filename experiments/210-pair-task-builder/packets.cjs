// Enrich the immutable 207 source packet. Each intervention is independently switchable.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {execFileSync} = require('node:child_process');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {indexSources, callerContext, summarize, norm} = require('../146-chiral-path-retrieval/graph.cjs');
const {walk, span} = require('../73-smt-path-feasibility/ast.cjs');

const folder = p => path.resolve(__dirname, p);
const json = p => JSON.parse(fs.readFileSync(folder(p)));
const registry = json('../203-guarded-write-pair-volume/manifest.json');
const queue = json('../205-all-pair-review/queue.json');
const baseline = JSON.parse(execFileSync(process.execPath, [folder('../207-pair-taint/packets.cjs')], {maxBuffer: 32 << 20}));
const cache = new Map();
const loc = (method, node = method.node) => {
  const {path:unit,startLine:start,endLine:end} = method.view.location(node);
  return {unit, start, end};
};

function sourceIndex(key) {
  if (cache.has(key)) return cache.get(key);
  const bundle = registry.bundles.find(b => b.key === key);
  const units = bundle.units.map((unit,i) => {
    const data = fs.readFileSync(folder('../../' + bundle.origins[i]));
    assert.equal(createHash('sha256').update(data).digest('hex'),unit.sha256);
    return {...unit,text:data.toString()};
  });
  const parsed = parseSources(units);
  assert.deepEqual(parsed.unresolved, []);
  const index = indexSources(parsed.views);
  const data = {index, bundle, lines:new Map(units.map(u=>[u.path,u.text.split('\n')]))};
  cache.set(key,data);
  return data;
}

function guardNodes(method) {
  const guards = [];
  for (const node of walk(method.node.body)) {
    if (node.nodeType === 'FunctionCall' && ['require','assert','_require'].includes(node.expression.name))
      guards.push(node.arguments[0]);
    if (node.nodeType === 'IfStatement' && [...walk(node.trueBody)].some(n =>
      n.nodeType === 'RevertStatement' || n.expression?.name === 'revert')) guards.push(node.condition);
  }
  return guards.filter(Boolean);
}

function guardsFor(ctx, entry) {
  const rows = [], seen = new Set();
  function visit(context, method, bindings, depth) {
    if (!method.node.body || depth > 3) return;
    const id = JSON.stringify([method.key,[...bindings]]);
    if (seen.has(id)) return;
    seen.add(id);
    const facts = summarize(context,method,bindings);
    for (const condition of guardNodes(method)) {
      const [lo,hi] = span(condition);
      const buckets = facts.buckets.filter(b => lo <= b.at && b.at < hi);
      const {start,end} = method.view.location(condition);
      rows.push({source:loc(method,condition),expression:method.view.text.slice(start,end),
        reads:[...new Set(buckets.flatMap(b=>[...b.f.read]))],
        cells:[...new Set(buckets.flatMap(b=>[...b.f.cells]))],
        bindings:Object.fromEntries(bindings),method:method.sig});
    }
    for (const e of facts.edges) visit(e.context,e.callee,new Map(e.args),depth+1);
  }
  visit(ctx,entry,new Map(),0);
  return rows;
}

function roleFacts(observations, raw, a, b, guards) {
  return observations.map((e,i) => {
    if (e.a) return {bCheck:'caller == '+e.b.subject,bGuard:e.b.guard,
      correspondence:{reference:{argument:e.b.subject,write:e.b.write,member:e.b.member},
        entry:{argument:e.a.subject,write:e.a.write,member:e.a.member},keyPattern:e.a.keyPattern},
      proposedOnA:e.obligation,question:'该账本键的持有人是否也有权决定 A 对这项额度的处置？'};
    const expr = raw[i].predicate;
    const idents = [...expr.matchAll(/\/(u\d+:\d+)/g)].map(m=>m[1]);
    const member = expr.match(/\.([a-z0-9_]+)\(/)?.[1];
    const bindingMember = expr.match(/\]\.([a-z0-9_]+)==/)?.[1];
    const matched = guards.filter(g => (!bindingMember || norm(g.expression).includes('.'+bindingMember)) &&
      (!member || norm(g.expression).includes(member)) &&
      idents.some(key=>g.reads.some(r=>r.endsWith('/'+key)) || g.cells.some(c=>c.includes('/'+key))));
    return {bCheck:e.predicate,bGuardCandidates:matched.map(g=>({source:g.source,expression:g.expression,bindings:g.bindings})),
      correspondence:{sharedCell:e.cell,entry:loc(a),reference:loc(b)},
      proposedOnA:e.predicate,question:'同一键所对应的对象在 A 执行此操作时是否也受这项条件约束？'};
  });
}

function adjacentDoc(lines,start) {
  let i=start-2;
  if (/^\s*\/\/\//.test(lines[i]||'')) {
    while (i>=0 && /^\s*\/\/\//.test(lines[i])) i--;
    return i+2;
  }
  if (/\*\/\s*$/.test(lines[i]||'')) {
    while (i>=0 && /^\s*\*/.test(lines[i])) i--;
    if (/^\s*\/\*\*/.test(lines[i]||'')) return i+1;
  }
  return start;
}

function lifecycle(base, row, data, ctx, entries, guards) {
  const {index,lines} = data;
  const wanted = new Set(), fields = new Map(), owners = new Set(ctx.chain);
  const limited = new Set(), sources = [], claims = [];
  for (const e of row.evidence) {
    if (e.a) {
      for (const side of [e.a,e.b]) {
        const owner = index.contracts.find(c=>c.methods.some(m=>m.loc.path===side.write.unit &&
          m.sig===side.write.method && m.loc.startLine<=side.write.line && side.write.line<=m.loc.endLine));
        assert.ok(owner);
        for (const c of index.lineage(owner)) owners.add(c);
        const key = side.identity.split('|')[2];
        wanted.add(key);
        limited.add('外部实现依据冻结源码匹配，部署实例绑定未核实');
      }
    } else for (const value of [e.predicate,e.cell]) {
      for (const match of value.matchAll(/\/(u\d+:\d+)/g)) wanted.add(match[1]);
    }
  }
  for (const g of guards) for (const r of g.reads) wanted.add(r.split('/').at(-1));
  for (const c of owners) for (const f of c.fields.values()) fields.set(f.key,f);
  const documents = new Map(base.documents.map(d=>[d.unit,new Set(d.lines.map(s=>Number(s.split(' ',1)[0])))]));
  const add = (unit,start,end) => {
    if (!documents.has(unit)) documents.set(unit,new Set());
    const selected = documents.get(unit);
    for (let i=start;i<=end;i++) selected.add(i);
  };
  for (const m of entries) add(m.loc.path,adjacentDoc(lines.get(m.loc.path),m.loc.startLine),m.loc.endLine);
  for (const key of wanted) {
    const f = fields.get(key);
    if (f) add(f.loc.path,adjacentDoc(lines.get(f.loc.path),f.loc.startLine),f.loc.endLine);
  }
  for (const c of owners) {
    const runtime = ctx.chain.includes(c) ? ctx : callerContext(c,index);
    for (const m of c.methods) {
      if (!m.node.body) continue;
      const local = summarize(runtime,m,new Map());
      const writes = new Set(local.buckets.flatMap(b=>[...b.f.write].map(r=>r.split('/').at(-1))).filter(k=>wanted.has(k)));
      if (!writes.size) continue;
      const place = loc(m);
      const selected = documents.get(place.unit) || new Set();
      const begin = adjacentDoc(lines.get(place.unit),place.start);
      let cost = 0;
      for (let n=begin;n<=place.end;n++) if (!selected.has(n)) cost++;
      if (cost && [...documents.values()].reduce((sum,s)=>sum+s.size,0)+cost>600) {
        limited.add('源码行预算省略写入函数 '+m.sig);
        continue;
      }
      sources.push({method:m.sig,source:place,fields:[...writes].map(k=>fields.get(k)?.node.name||k)});
      add(place.unit,begin,place.end);
      for (const mod of m.node.modifiers||[]) {
        const def = runtime.target(m,mod.modifierName,(mod.arguments||[]).length,true);
        if (def?.node.body) add(def.loc.path,def.loc.startLine,def.loc.endLine);
        else limited.add('未解析写入函数的 modifier '+(mod.modifierName.name||mod.modifierName.namePath));
      }
    }
  }
  for (const g of guards) {
    const place=g.source;
    add(place.unit,place.start,place.end);
    claims.push({condition:g.expression,method:g.method,source:place,arguments:g.bindings});
    if (/\w+\.\w+\s*\(/.test(g.expression))
      limited.add('未由本包确认外部 getter 或库调用的具体运行时实现：'+g.expression);
  }
  return {documents:[...documents].map(([unit,selected])=>({unit,lines:[...selected].sort((a,b)=>a-b)
    .map(n=>n+' '+lines.get(unit)[n-1])})),stateEvidence:{conditions:claims,writers:sources,
      limits:[...limited],scope:'声明对应的合约和继承范围；仅列出可解析的写入。源码注释表示所述意图。'}};
}

const packets = queue.map((row,i) => {
  const base=baseline[i], data=sourceIndex(row.bundle);
  const contexts=data.index.roots.filter(c=>c.node.name===row.contract).map(c=>callerContext(c,data.index));
  const ctx=contexts.find(c=>['a','b'].every(k=>{
    const m=c.entries.get(row[k]);
    return m && m.loc.startLine===row.locations[k][1] &&
      data.bundle.origins[data.bundle.units.findIndex(u=>u.path===m.loc.path)]===row.locations[k][0];
  }));
  assert.ok(ctx);
  const a=ctx.entries.get(row.a), b=ctx.entries.get(row.b);
  const bGuards=guardsFor(ctx,b);
  const roles={roleMapping:roleFacts(base.observations,row.evidence,a,b,bGuards)};
  const state=lifecycle(base,row,data,ctx,[a,b],[...guardsFor(ctx,a),...bGuards]);
  return {roles:{...base,...roles},state:{...base,...state},both:{...base,...roles,...state}};
});
process.stdout.write(JSON.stringify(packets));
