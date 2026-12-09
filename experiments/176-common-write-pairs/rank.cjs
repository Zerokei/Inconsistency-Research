// The only analysis input is an opaque directory of neutral Solidity units.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {indexSources, callerContext, summarize} = require('../146-chiral-path-retrieval/graph.cjs');

const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const compare = (a, b) => a < b ? -1 : a > b ? 1 : 0;

function rankContract(runtime, index) {
  const ctx = callerContext(runtime, index);
  const methods = [...ctx.entries.values()].filter(m =>
    !['pure', 'view'].includes(m.node.stateMutability) && !m.node.constant);
  methods.sort((a,b) => compare(a.loc.path, b.loc.path) || a.loc.start-b.loc.start);
  const locals = new Map();
  function local(m) {
    if (!locals.has(m)) {
      const {buckets, edges} = summarize(ctx, m, new Map());
      const writes = new Set(buckets.flatMap(b => [...b.f.write]));
      const calls = edges.filter(e => e.context === ctx &&
        e.callee.node.nodeType === 'FunctionDefinition' &&
        e.args.every(([k,v]) => k !== '@sender' || v === 'msg.sender')).map(e => e.callee);
      locals.set(m, {writes, calls});
    }
    return locals.get(m);
  }
  const entries = methods.map(m => {
    const seen = new Set(), writes = new Set(), stack = [m];
    while (stack.length) {
      const next = stack.pop();
      if (seen.has(next)) continue;
      seen.add(next);
      const info = local(next);
      for (const field of info.writes) writes.add(field);
      for (const callee of info.calls) stack.push(callee);
    }
    return {method:m, writes, direct:local(m).writes, seen};
  });
  const freq = new Map();
  for (const entry of entries)
    for (const field of entry.writes) freq.set(field, (freq.get(field) || 0)+1);
  const candidates = [];
  for (const [i,a] of entries.entries()) {
    for (let j=i+1; j<entries.length; j++) {
      const b = entries[j];
      if (a.seen.has(b.method) || b.seen.has(a.method)) continue;
      const shared = [...a.writes].filter(field => b.writes.has(field)).sort();
      if (!shared.length) continue;
      const weight = shared.reduce((sum,field) => sum+1/(freq.get(field)-1),0);
      const union = a.writes.size + b.writes.size - shared.length;
      const direct = shared.filter(field => a.direct.has(field) && b.direct.has(field)).length;
      candidates.push({i,j,weight:+weight.toFixed(12),jaccard:+(shared.length/union).toFixed(12),direct});
    }
  }
  candidates.sort((a,b) => b.weight-a.weight || b.jaccard-a.jaccard || b.direct-a.direct || a.i-b.i || a.j-b.j);
  return {contract:runtime.node.name, unit:runtime.loc.path, start:runtime.loc.startLine,
    entries:entries.map(e=>({signature:e.method.sig, unit:e.method.loc.path, line:e.method.loc.startLine,
      writes:[...e.writes].sort(), direct:[...e.direct].sort()})), candidates};
}

function run(folder) {
  const units = read(path.join(folder,'units.json')).map(spec => {
    const bytes = fs.readFileSync(path.join(folder,spec.path));
    assert.equal(hash(bytes), spec.sha256);
    return {...spec,text:bytes.toString('utf8')};
  });
  const {views,unresolved} = parseSources(units);
  assert.equal(unresolved.length,0,JSON.stringify(unresolved));
  assert.equal(views.length,units.length);
  const index = indexSources(views);
  const contracts = index.roots.filter(r => r.node.fullyImplemented !== false &&
    !r.methods.some(m => /^test(?:[A-Z_]|$)/.test(m.node.name || '')) &&
    !/^(?:Mock|Test|Harness|Exploit)(?:[A-Z_]|$)/.test(r.node.name));
  return {modes:views.map(v=>({unit:v.path,mode:v.mode})), contracts:contracts.map(r=>rankContract(r,index))};
}

const [input, output] = process.argv.slice(2);
fs.mkdirSync(output, {recursive:true});
for (const sample of fs.readdirSync(input).sort()) {
  const ranked = run(path.join(input,sample));
  fs.writeFileSync(path.join(output,sample+'.json'),JSON.stringify(ranked)+'\n',{flag:'wx'});
  console.log(sample,ranked.contracts.length);
}
