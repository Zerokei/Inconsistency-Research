'use strict';
const fs = require('node:fs');
const {createHash} = require('node:crypto');
const {compile} = require('../../Scanner/scanner/compiler.cjs');
const {build} = require('../../Scanner/scanner/authorization/frontend.cjs');
const {normalize} = require('./normalize.cjs');
const {files,settings,compiler,normalize:enabled} = JSON.parse(fs.readFileSync(0,'utf8'));
const solc = require(compiler);
const raw = {language:'Solidity',sources:Object.fromEntries(files.map(f=>[f.unit,{content:f.text}])),
  settings:{...settings,outputSelection:{'*':{'*':['evm.bytecode.object','evm.methodIdentifiers']}}}};
const output = JSON.parse((solc.compileStandardWrapper || solc.compile).call(solc,JSON.stringify(raw)));
const errors = (output.errors || []).filter(e=>e.severity==='error');
if (errors.length) throw Error(errors.map(e=>e.message).join('\n'));
const ctx = compile(files,settings,solc);
if (ctx.errors) throw Error(ctx.errors.join('\n'));
const evidence = enabled ? normalize(ctx,output.contracts) : [];
const {rows,state} = build(ctx,false);
for (const row of rows) {
  const code = output.contracts[row.entry.host_file][row.entry.host].evm.bytecode.object;
  row.entry.bytecode = code ? createHash('sha256').update(code).digest('hex') : null;
}
process.stdout.write(JSON.stringify({rows,state,evidence,compiler:solc.version()}));
