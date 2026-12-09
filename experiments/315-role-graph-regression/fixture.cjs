'use strict';
// Compile the legal reference contract with the frozen project front end.
const fs = require('node:fs');
const path = require('node:path');
const {compiledSources} = require('../../Scanner/scanner/rules/116-source-ast.cjs');
const {span} = require('../../Scanner/scanner/rules/73-ast.cjs');
const {entryList, irFor, model, sha} = require('../313-role-graph-project-solve/frontend.cjs');
const {compact, declarations} = require('../313-role-graph-project-solve/effects.cjs');
const root = path.resolve(__dirname, '../..');
const compiler = JSON.parse(fs.readFileSync(path.join(__dirname, 'manifest.json'))).fixture_compiler;
const binary = path.join(root, compiler.path);
if (sha(fs.readFileSync(binary)) !== compiler.sha256) throw Error('compiler fingerprint');
const solc = require('../../Scanner/node_modules/solc/wrapper')(require(binary));
if (solc.version() !== compiler.version) throw Error('compiler version');
const file = 'SafeLedger.sol', raw = fs.readFileSync(path.join(__dirname, file)), text = raw.toString();
const build = {language:'Solidity',sources:{[file]:{content:text}},settings:{outputSelection:{
    '*':{'':['ast'],'*':['evm.bytecode.object']}}}};
const out = JSON.parse(solc.compile(JSON.stringify(build)));
if ((out.errors || []).some(e => e.severity === 'error')) throw Error(JSON.stringify(out.errors));
const objects = Object.entries(out.contracts[file]).map(([name,v]) => ({
    name,file,object_length:v.evm.bytecode.object.length,object_sha256:sha(v.evm.bytecode.object)}));
const sources = [{path:file,unit:file,text,role:'production',sha256:sha(raw)}];
const units = compiledSources(sources,out,compiler.version).views.map(u => ({...u,
    text:n => u.raw.subarray(...span(n)).toString(), lineAt:n => u.location(n).startLine,
    compiledBytes:objects.filter(o => o.object_length),file:u.path}));
const {entries,m} = entryList(units), names = new Map(units.map(u => [u.sha,u.path]));
const rows = entries.map(r => {
    const u=m.source(r.fn), loc=u.location(r.fn);
    const rawIR = JSON.stringify(compact(irFor(units,r),m,names));
    return {entry:{host:r.host.name,host_file:r.u.path,owner:r.decl.name,file:u.path,
        signature:model.signature(r.fn),kind:r.fn.kind,line:loc.startLine,end:loc.endLine,
        codegen:r.emitted,ir:sha(rawIR)},rawIR};
});
process.stdout.write(JSON.stringify({source_sha256:sha(raw),compiler:compiler.version,objects,
    state:declarations(m,new Set(entries.map(r => r.host))),rows}));
