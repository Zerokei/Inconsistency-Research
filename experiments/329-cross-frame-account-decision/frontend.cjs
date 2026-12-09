'use strict';
const fs = require('node:fs');
const crypto = require('node:crypto');
const model = require('../../Scanner/scanner/rules/218-model.cjs');
const {compile} = require('../../Scanner/scanner/compiler.cjs');
const sha = raw => crypto.createHash('sha256').update(raw).digest('hex');
// The archived IR abbreviates alternatives inside other alternatives. Keep
// bounded nested provenance in this experiment's isolated compiler process.
const reduce = model.reduceValue;
model.reduceValue = value => {
  let remaining = 100;
  function visit(v, depth) {
    const out = reduce(v);
    if (!v?.alternatives?.length) return out;
    if (depth >= 8 || v.alternatives.length > remaining) {
      delete out.alternatives;
      out.origin_precision = 'conservative';
      return out;
    }
    remaining -= v.alternatives.length;
    out.alternatives = v.alternatives.map(a => ({conditions:a.conditions, value:visit(a.value,depth+1)}));
    return out;
  }
  return visit(value,0);
};
const {build} = require('../../Scanner/scanner/authorization/frontend.cjs');
const input = JSON.parse(fs.readFileSync(0,'utf8'));
const solc = require(input.compiler);
const compileStd = solc.compileStandardWrapper || solc.compile;
const compiled = JSON.parse(compileStd.call(solc,JSON.stringify({
  language:'Solidity',sources:Object.fromEntries(input.files.map(s => [s.unit,{content:s.text}])),
  settings:{...input.settings,outputSelection:{'*':{'*':['evm.bytecode.object']}}},
})));
const errors = (compiled.errors || []).filter(e=>e.severity==='error');
if (errors.length) throw Error(errors.map(e=>e.message).join('\n'));
const ctx=compile(input.files,input.settings,solc);
if (ctx.errors) throw Error(ctx.errors.join('\n'));
const {rows,state}=build(ctx,false);
for (const row of rows) {
  row.entry.codegen = !!compiled.contracts[row.entry.host_file]?.[row.entry.host]?.evm.bytecode.object;
  if (row.ir) row.entry.ir = sha(JSON.stringify(row.ir));
}
process.stdout.write(JSON.stringify({rows,state,compiler:solc.version()}));
