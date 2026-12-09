'use strict';
const fs = require('node:fs');
const {compile} = require('../../Scanner/scanner/compiler.cjs');
const {load, select} = require('./compiler.cjs');
for (const job of JSON.parse(fs.readFileSync(0, 'utf8'))) {
  const result = {id:job.id};
  try {
    result.version = select(job.compiler, job.sources);
    const solc = load(result.version);
    result.compiler = solc.version();
    if (job.compiler?.includes('+commit.') && !result.compiler.startsWith(job.compiler.replace(/^v/,'')))
      throw Error('Solidity commit mismatch');
    const ctx = compile(job.sources, job.settings, solc);
    if (ctx.errors) {
      result.status = 'compile_error';
      result.errors = ctx.errors.slice(0,8);
    } else {
      const actual = {};
      for (const view of ctx.views) {
        const names = view.tree.nodes.filter(n=>n.nodeType==='ContractDefinition' && view.production(n))
          .map(n=>n.name).sort();
        if (names.length) actual[view.path] = names;
        const expected = job.sources.find(s=>s.path===view.path).contracts || [];
        if (JSON.stringify(names)!==JSON.stringify([...expected].sort()))
          throw Error('Compiled target set differs from the allowlist in '+view.path);
      }
      result.status = Object.keys(actual).length ? 'ready' : 'context_only';
      result.production = actual;
      result.typed_source_count = ctx.views.length;
    }
  } catch(e) {
    result.status = 'blocked';
    result.errors = [String(e.message)];
  }
  console.log(JSON.stringify(result));
}
