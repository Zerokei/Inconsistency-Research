'use strict';
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const {compile}=require('../../Scanner/scanner/compiler.cjs');
const {build}=require('../../Scanner/scanner/authorization/frontend.cjs');
const {summaries}=require('./returns.cjs');
const {summarize}=require('./deltas.cjs');
const {files,settings,compiler}=JSON.parse(fs.readFileSync(0,'utf8'));
const solc=require(compiler), run=solc.compileStandardWrapper || solc.compile;
const raw={language:'Solidity',sources:Object.fromEntries(files.map(f=>[f.unit,{content:f.text}])),
  settings:{...settings,outputSelection:{'*':{'*':['evm.bytecode.object']}}}};
const compiled=JSON.parse(run.call(solc,JSON.stringify(raw)));
const errors=(compiled.errors || []).filter(e=>e.severity==='error');
if (errors.length) throw Error(errors.map(e=>e.message).join('\n'));
const ctx=compile(files,settings,solc);
if (ctx.errors) throw Error(ctx.errors.join('\n'));
const {rows,state}=build(ctx,false);
const version=solc.version().split('.').map(Number);
for (const row of rows) {
  const code=compiled.contracts[row.entry.host_file][row.entry.host].evm.bytecode.object;
  row.entry.bytecode=code && createHash('sha256').update(code).digest('hex');
}
process.stdout.write(JSON.stringify({rows,state,returns:summaries(ctx),deltas:version[0]===0 && version[1]>=8?summarize(ctx):{},compiler:solc.version()}));
