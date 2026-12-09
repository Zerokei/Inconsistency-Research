'use strict';
const fs = require('node:fs');
const crypto = require('node:crypto');
const path = require('node:path');
const zlib = require('node:zlib');
const dirs = path.resolve(__dirname, '../../experiments/303-scanner-037-full-rescan/sources');
const gzread = p => JSON.parse(zlib.gunzipSync(fs.readFileSync(p)));
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const {span, walk} = require('../../Scanner/scanner/rules/73-ast.cjs');
const {compiledSources} = require('../../Scanner/scanner/rules/116-source-ast.cjs');
const model = require('../../Scanner/scanner/rules/218-model.cjs');
// The pinned read-only declaration index is identical for every entry in one compiler invocation.
// The shared IR implements index construction inside each extract(). Memoize only that operation.
const index = model.index, cache = new WeakMap();
model.index = units => {
  if (!cache.has(units)) cache.set(units, index(units));
  return cache.get(units);
};
// The frozen extractor keys receive/fallback by ABI signature alone. Restrict its
// entry selection to the actual declaration selected in this compilation.
const Module = require('node:module');
const engineFile = require.resolve('../../Scanner/scanner/rules/218-engine.cjs');
const local = new Module(engineFile, module);
local.filename = engineFile;
local.paths = Module._nodeModulePaths(path.dirname(engineFile));
const source = fs.readFileSync(engineFile, 'utf8');
const selection = 'node.name !== target.function ||';
if (source.split(selection).length !== 2) throw Error('Frozen entry selector changed');
const exact = source.replace(selection, selection + ' node.id !== target.declaration_id ||');
local._compile(exact + '\nmodule.exports.Engine = Engine;\n', engineFile);
class CompletionIR extends local.exports.Engine {
  run(frame, parent) {
    const result = super.run(frame, parent);
    frame.row.success_conditions = result.success ? [...result.success.guards] : null;
    return result;
  }
}
const {addEncodedPulls} = require('../../Scanner/scanner/rules/250-encoded-pull.cjs');
const cachedIndex = model.index;
model.index = index;
const bounds = {maxFrames: 650, maxSteps: 26000, maxDepth: 12, maxBranches: 850};

function input(job, number) {
  const profile = gzread(path.join(__dirname, 'inputs.json.gz'))[job].profiles.find(p => p.number === number);
  const receipt = gzread(path.join(__dirname, 'runs', job, String(number).padStart(2, '0') + '-compile.json.gz'));
  if (receipt.config_sha256 !== profile.config_sha256) throw Error('Unmatched compile receipt');
  return {profile, receipt};
}

function unitsFor(profile, group, folder) {
  const ast = zlib.gunzipSync(fs.readFileSync(path.join(folder, group.ast_sha256 + '.json.gz')));
  if (sha(ast) !== group.ast_sha256) throw Error('Invalid AST');
  const sources = group.files.map(name => {
    const u = profile.sources.find(s => s.path === name);
    const bytes = zlib.gunzipSync(fs.readFileSync(path.join(dirs, u.sha256.slice(0, 2), u.sha256 + '.gz')));
    if (sha(bytes) !== u.sha256) throw Error('Source hash mismatch');
    return {...u, unit: name, text: bytes.toString(), role: group.production.includes(name) ? 'production' : 'dependency',
      target_scope: {dependency_only_sections: profile.sections[name] || []}};
  });
  const {views} = compiledSources(sources, {sources: JSON.parse(ast.toString())}, profile.compiler.version);
  return views.map((v, i) => ({...v, text: n => v.raw.subarray(...span(n)).toString(), lineAt: n => v.location(n).startLine,
    target_scope: sources[i].target_scope, compiledBytes: group.objects.filter(c => c.file === v.path && c.object_length > 0),
    file: v.path}));
}

function entryList(units) {
  const m = cachedIndex(units), entries = [];
  for (const host of m.contracts) {
    const u = m.source(host);
    if (host.contractKind !== 'contract' || host.abstract || host.fullyImplemented === false || !u.production(host)) continue;
    const emitted = u.compiledBytes.some(o => o.name === host.name);
    const methods = new Map();
    for (const parent of m.bases(host)) for (const fn of parent.nodes) {
      if (fn.nodeType !== 'FunctionDefinition' || fn.kind === 'constructor' || fn.isConstructor ||
          !['public', 'external'].includes(fn.visibility)) continue;
      const sig = model.signature(fn);
      const key = (fn.kind === 'receive' ? 'receive' : '') + sig;
      if (!methods.has(key)) methods.set(key, fn);
    }
    for (const fn of methods.values()) {
      if (!fn.body || fn.constant || ['pure', 'view'].includes(fn.stateMutability)) continue;
      entries.push({host, fn, u, decl: m.owners.get(fn.id), emitted});
    }
  }
  return {entries, m};
}

function irFor(units, row) {
  const target = {contract: row.host.name, function: row.fn.name, signature: model.signature(row.fn),
    declaration_id: row.fn.id, declaring_contract: row.decl.name, source_sha256: row.u.sha};
  const ir = new CompletionIR(units, bounds).extract(target);
  if (ir.entry.declaration_id !== row.fn.id) throw Error('Distinct fallback/receive declaration not resolved');
  if (ir.effects.some(e => e.kind === 'low_level_call') || ir.unresolved.some(r => r.reason === 'inline_assembly_not_fully_modeled'))
    return addEncodedPulls(ir, units);
  return ir;
}
module.exports = {input, unitsFor, entryList, irFor, bounds, model, walk, sha};
