'use strict';

const fs = require('node:fs');
const {walk, callable} = require('../../73-smt-path-feasibility/ast.cjs');
const {runPlan} = require('../../71-forwarding-census/v5/smt/v2/run.cjs');
const {compileContext, loadContexts} = require('../../71-forwarding-census/v5/smt/v2/compile-context.cjs');
const {selected,scope}=runPlan();
const pinned=loadContexts(require('../../71-forwarding-census/v5/smt/v2/manifest.json'));
const wanted=new Set(JSON.parse(fs.readFileSync(0,'utf8'))), cache=new Map(), result={};
for (const row of selected.filter(r=>wanted.has(r.id))) {
  const declarations=new Map(), frames=row.witness.call_path;
  for (const [i,f] of frames.entries()) {
    const project=row.entry.project,key=project+'/'+f.source_sha256;
    if (!cache.has(key)) {
      const units=scope.units.filter(u=>u.project===project);
      cache.set(key,compileContext(units.find(u=>u.sha===f.source_sha256),units,pinned));
    }
    const ctx=cache.get(key);
    if (ctx.error) continue;
    const spot=ctx.locate(f,i===frames.length-1);
    for (const node of walk(spot.func.body)) {
      if (node.nodeType!=='FunctionCall') continue;
      // Follow actual compiler references, including interface casts passed to library methods.
      const head=callable(node);
      const decl=ctx.byId.get(head.referencedDeclaration);
      const owner=decl?.nodeType==='FunctionDefinition' ? ctx.byId.get(decl.scope) : decl;
      if (owner?.contractKind!=='interface') continue;
      const at=ctx.ref(owner);
      if (at.sha!==f.source_sha256) continue;
      const id=at.sha+':'+at.byte;
      const spans=owner.nodes.filter(n=>n.nodeType==='FunctionDefinition' && !n.body).map(n=>({
        line:ctx.ref(n).line,length:ctx.literal(n).split('\n').length,
      }));
      declarations.set(id,{sha:at.sha,name:owner.name,spans});
    }
  }
  result[row.id]=[...declarations.values()];
}
process.stdout.write(JSON.stringify(result));
