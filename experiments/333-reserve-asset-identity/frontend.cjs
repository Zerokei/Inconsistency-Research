'use strict';
const fs=require('node:fs'),Module=require('node:module'),{createHash}=require('node:crypto');
const {compile}=require('../../Scanner/scanner/compiler.cjs');
const {compact,declarations}=require('../../Scanner/scanner/authorization/effects.cjs');
const {signature}=require('../../Scanner/scanner/rules/218-model.cjs');
const {provenance,facts}=require('./provenance.cjs');
// Use the same audited frontend class and entry enumeration in both projections.
// Export the private class inside this isolated process; the frozen Scanner stays intact.
const path=require.resolve('../../Scanner/scanner/authorization/frontend.cjs');
const mod=new Module(path,module);
mod.filename=path;
mod.paths=require('node:module')._nodeModulePaths(require('node:path').dirname(path));
mod._compile(fs.readFileSync(path,'utf8')+'\nObject.assign(module.exports,{CompletionIR,entryList,bounds});',path);
const {entryList,CompletionIR,bounds}=mod.exports;
const Engine=provenance(CompletionIR);
const {files,settings,compiler,objects}=JSON.parse(fs.readFileSync(0,'utf8'));
const solc=require(compiler);
const selection={};
if (objects) {
  for (const {file,name} of objects) (selection[file] ||= {})[name]=['evm.bytecode.object'];
} else selection['*']={'*':['evm.bytecode.object']};
const req={language:'Solidity',sources:Object.fromEntries(files.map(f=>[f.unit,{content:f.text}])),
  settings:{...settings,outputSelection:selection}};
const compiled=JSON.parse((solc.compileStandardWrapper||solc.compile).call(solc,JSON.stringify(req)));
if ((compiled.errors||[]).some(e=>e.severity==='error')) throw Error(JSON.stringify(compiled.errors));
const ctx=compile(files,settings,solc);
if (ctx.errors) throw Error(ctx.errors.join('\n'));
const {entries,m}=entryList(ctx.units);
const names=new Map(ctx.units.map(u=>[u.sha,u.path]));
const rows=[],state=declarations(m,new Set(entries.map(e=>e.host)));
for (const {fn,host,u,decl} of entries) {
  const unit=m.source(fn),entry={host:host.name,file:unit.path,host_file:u.path,
    line:unit.location(fn).startLine,signature:signature(fn)};
  const code=compiled.contracts?.[u.path]?.[host.name]?.evm.bytecode.object;
  entry.bytecode=code ? createHash('sha256').update(code).digest('hex') : null;
  if (!code) {rows.push({entry,error:'no bytecode'});continue;}
  const engine=new Engine(ctx.units,bounds);
  const raw=engine.extract({contract:host.name,function:fn.name,signature:entry.signature,
    declaration_id:fn.id,declaring_contract:decl.name,source_sha256:u.sha});
  rows.push({entry,ir:compact(raw,m,names),facts:facts(raw,m)});
}
process.stdout.write(JSON.stringify({rows,state,compiler:solc.version()}));
