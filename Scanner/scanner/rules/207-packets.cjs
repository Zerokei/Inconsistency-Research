const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {parseSources} = require('./116-source-ast.cjs');
const {indexSources,callerContext,summarize} = require('./146-graph.cjs');
function packet(row, index, bundle) {
  const ctxs = index.roots.filter(c => c.node.name===row.contract).map(c => callerContext(c,index));
  const [ctx] = ctxs.filter(c => ['a','b'].every(k => {
    const m=c.entries.get(row[k]);
    return m && m.loc.startLine===row.locations[k][1] &&
      bundle.origins[bundle.units.findIndex(s=>s.path===m.loc.path)]===row.locations[k][0];
  }));
  assert.ok(ctx);
  const records = new Map(), traces = [];
  function add(m) { records.set(m.key,m); }
  function trace(c,m,bindings,depth,seen) {
    add(m);
    if (seen.has(m.key) || depth>2) return;
    const local = summarize(c,m,bindings);
    for (const e of local.edges) {
      traces.push({from:m.sig,to:e.callee.sig,arguments:Object.fromEntries(e.args),unit:m.loc.path});
      trace(e.context,e.callee,new Map(e.args),depth+1,new Set([...seen,m.key]));
    }
  }
  const names = new Map();
  for (const c of index.contracts) {
    names.set(c.key,c.node.name);
    for (const f of c.fields.values()) names.set(f.key,f.node.name);
  }
  const decode = value => value.replace(/u\d+:\d+/g,key=>names.get(key) ?? key);
  const observations = row.evidence.map(e => {
    if (e.predicate) {
      return Object.fromEntries(Object.entries(e).map(([k,v])=>[k,decode(v)]));
    }
    for (const side of [e.a,e.b]) {
      for (const p of [...side.trace,side.write]) {
        const m=index.contracts.flatMap(c=>c.methods).find(m=>m.loc.path===p.unit && m.sig===p.method &&
          m.loc.startLine<=p.line && p.line<=m.loc.endLine);
        assert.ok(m);
        add(m);
      }
    }
    return e;
  });
  for (const k of ['a','b']) trace(ctx,ctx.entries.get(row[k]),new Map(),0,new Set());
  // Show same-runtime producers of the selected storage and predicate. These supply lifecycle context.
  const ids = new Set(row.evidence.flatMap(e=>[e.cell,e.predicate].filter(Boolean)
    .flatMap(s=>Array.from(s.matchAll(/\/(u\d+:\d+)/g),m=>m[1]))));
  const fields = ctx.chain.flatMap(c=>[...c.fields.values()]).filter(f=>ids.has(f.key));
  for (const field of fields) {
    add(field);
    for (const c of ctx.chain) for (const m of c.methods) {
      if (!m.node.body) continue;
      const lines=m.view.text.split('\n').slice(m.loc.startLine-1,m.loc.endLine);
      // Supplementary occurrences are navigation context, never standalone proof of a writer.
      for (const [i,line] of lines.entries()) {
        if (!new RegExp('\\b'+field.node.name+'\\b').test(line)) continue;
        const lineNo=m.loc.startLine+i;
        records.set(m.key+'#'+lineNo,{...m,loc:{...m.loc,startLine:lineNo,endLine:lineNo}});
      }
    }
  }
  const linesByUnit = new Map();
  for (const m of records.values()) {
    if (!linesByUnit.has(m.loc.path)) linesByUnit.set(m.loc.path,new Set());
    const lines=linesByUnit.get(m.loc.path);
    for(let i=m.loc.startLine;i<=m.loc.endLine;i++) lines.add(i);
  }
  const documents = [...linesByUnit].map(([unit,selected])=>{
    const lines=[...records.values()].find(m=>m.loc.path===unit).view.text.split('\n');
    return {unit,lines:[...selected].sort((a,b)=>a-b).map(i=>i+' '+lines[i-1])};
  });
  return {entry:row.a,reference:row.b,contract:row.contract,observations,traces,documents};
}
module.exports={packet};
