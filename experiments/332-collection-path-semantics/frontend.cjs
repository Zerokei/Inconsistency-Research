'use strict';
const fs=require('node:fs'),Module=require('node:module'),{createHash}=require('node:crypto');
const {compile}=require('../../Scanner/scanner/compiler.cjs');
const {compact}=require('../../Scanner/scanner/authorization/effects.cjs');
const {signature,formals}=require('../../Scanner/scanner/rules/218-model.cjs');
const {specialize,dynamic,Unsupported}=require('./extent.cjs');
// Use the same audited frontend class and entry enumeration in both projections.
// Export the private class inside this isolated process; the frozen Scanner stays intact.
const path=require.resolve('../../Scanner/scanner/authorization/frontend.cjs');
const mod=new Module(path,module);
mod.filename=path;
mod.paths=require('node:module')._nodeModulePaths(require('node:path').dirname(path));
mod._compile(fs.readFileSync(path,'utf8')+'\nObject.assign(module.exports,{CompletionIR,entryList,bounds});',path);
const {entryList,CompletionIR,bounds,build}=mod.exports;
const Engine=specialize(CompletionIR);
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
const {rows,state}=build(ctx,false);
const fixedRoles=[...m.declarations.values()].filter(d=>d.stateVariable && d.mutability==='immutable' &&
  ['address','address payable'].includes(d.typeDescriptions?.typeString)).map(d=>d.id);
for (const [i,{fn,host,u,decl}] of entries.entries()) {
  const row=rows[i],sig=signature(fn);
  if (row.entry.host!==host.name || row.entry.signature!==sig) throw Error('misaligned source entry');
  const code=compiled.contracts[row.entry.host_file]?.[host.name]?.evm.bytecode.object;
  row.entry.bytecode=code?createHash('sha256').update(code).digest('hex'):null;
  row.array_args=formals(fn).flatMap((p,j)=>dynamic(p)?[j]:[]);
  if (!row.array_args.length || !code || !row.ir) {delete row.ir; continue;}
  const engine=new Engine(ctx.units,bounds);
  try {
    const ir=engine.extract({contract:host.name,function:fn.name,signature:sig,declaration_id:fn.id,
      declaring_contract:decl.name,source_sha256:u.sha});
    if (ir.bounds.truncated || ir.unresolved.length) row.limit='incomplete IR';
    else row.slice=compact(ir,m,names);
  } catch (error) {
    if (!(error instanceof Unsupported)) throw error;
    row.limit=error.message;
  }
  row.trace=engine.trace;
}
process.stdout.write(JSON.stringify({rows,state,fixedRoles,compiler:solc.version()}));
