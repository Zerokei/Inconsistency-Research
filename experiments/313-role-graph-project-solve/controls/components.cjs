'use strict';
// Run the separately locked component and fixed counterpart with the project front end.
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const {entryList, irFor, model, sha} = require('../frontend.cjs');
const {compact, declarations} = require('../effects.cjs');
const {compiledSources} = require('../../../Scanner/scanner/rules/116-source-ast.cjs');
const {span} = require('../../../Scanner/scanner/rules/73-ast.cjs');
const root = path.resolve(__dirname, '../../..');
const [key, cache] = process.argv.slice(2);
const spec = JSON.parse(fs.readFileSync(path.join(__dirname, 'inputs.json')))
  .find(item => item.key === key);
if (spec.project) {
  const project = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(__dirname,'../inputs.json.gz'))))[spec.project];
  const profile = project.profiles.find(p => p.number === spec.profile);
  spec.compiler = profile.compiler;
  spec.settings = {...profile.settings, ...spec.overrides};
  spec.sources = profile.sources.map(s => ({...s, role:spec.production.includes(s.path) ? 'production' : 'dependency'}));
}
const binary = path.join(root, spec.compiler.path);
if (sha(fs.readFileSync(binary)) !== spec.compiler.sha256) throw Error('Compiler hash');
const solc = require('../../../Scanner/node_modules/solc/wrapper')(require(binary));
if (solc.version() !== spec.compiler.version) throw Error('Compiler version');
const files = spec.sources.map(s => {
  const raw = s.source_path ? fs.readFileSync(path.join(root, s.source_path)) :
    zlib.gunzipSync(fs.readFileSync(path.join(root, 'experiments/303-scanner-037-full-rescan/sources',
      s.sha256.slice(0,2), s.sha256 + '.gz')));
  if (sha(raw) !== s.sha256) throw Error('Source hash');
  return {...s, unit: s.path, text: raw.toString()};
});
const selection = {'*': {'': ['ast']}};
for (const file of files.filter(s=>s.role==='production')) selection[file.path] = {'*':['evm.bytecode.object']};
const input = {language: 'Solidity', sources: Object.fromEntries(files.map(s => [s.path, {content:s.text}])),
  settings: {...spec.settings, outputSelection: selection}};
const output = JSON.parse(solc.compile(JSON.stringify(input)));
const errors = (output.errors || []).filter(e => e.severity === 'error');
if (errors.length) throw Error(errors.map(e => e.message).join('\n'));
const objects = Object.entries(output.contracts).flatMap(([file, defs]) => Object.entries(defs).map(([name,c]) => {
  const object = c.evm.bytecode.object;
  return {file, name, object_length: object.length, object_sha256: sha(object)};
}));
const units = compiledSources(files,output,spec.compiler.version).views.map(v => ({...v,
  text:n => v.raw.subarray(...span(n)).toString(), lineAt:n => v.location(n).startLine,
  compiledBytes:objects.filter(o => o.object_length && o.file === v.path), file:v.path}));
const {entries, m} = entryList(units);
const names = new Map(units.map(u => [u.sha,u.path]));
const rows = [];
for (const r of entries) {
  const u = m.source(r.fn), loc = u.location(r.fn), ir = irFor(units,r);
  const bytes = Buffer.from(JSON.stringify(compact(ir,m,names))), digest = sha(bytes);
  fs.writeFileSync(path.join(cache,'ir',digest+'.json.gz'),zlib.gzipSync(bytes));
  rows.push({host:r.host.name, host_file:r.u.path, owner:r.decl.name, file:u.path,
    signature:model.signature(r.fn), kind:r.fn.kind || 'function', line:loc.startLine, end:loc.endLine,
    codegen:r.emitted, ir:digest, bounded:ir.bounds.truncated});
}
const group = {ast_sha256:sha(JSON.stringify(output.sources)), state:declarations(m,new Set(entries.map(r=>r.host))),entries:rows};
process.stdout.write(zlib.gzipSync(JSON.stringify({groups:[group],uncompiled:[],objects,
  input_sha256:sha(JSON.stringify(input)),compiler:solc.version()})));
