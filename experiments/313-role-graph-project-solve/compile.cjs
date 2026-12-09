'use strict';
// Only hash-locked profiles from this offline benchmark are accepted.
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const crypto = require('node:crypto');
const base = path.resolve(__dirname, '../..');
const sha = data => crypto.createHash('sha256').update(data).digest('hex');
const lock = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(__dirname, 'inputs.json.gz'))));
const [job, number, cache] = process.argv.slice(2);
const profile = lock[job].profiles.find(p => p.number === Number(number));
const plan = JSON.parse(fs.readFileSync(0, 'utf8')); // import edges derived from these exact source bytes
const binary = path.join(base, profile.compiler.path);
if (sha(fs.readFileSync(binary)) !== profile.compiler.sha256) throw Error('Compiler hash mismatch');
const legacy = profile.compiler.version.startsWith('0.4.10+');
const solc = legacy ? require(path.dirname(binary)) : require('../../Scanner/node_modules/solc/wrapper')(require(binary));
if (solc.version() !== profile.compiler.version) throw Error('Compiler version mismatch: ' + solc.version());
const sources = new Map();
for (const u of profile.sources) {
  const source = zlib.gunzipSync(fs.readFileSync(path.join(base, 'experiments/303-scanner-037-full-rescan/sources',
    u.sha256.slice(0, 2), u.sha256 + '.gz')));
  if (sha(source) !== u.sha256) throw Error('Source hash mismatch');
  sources.set(u.path, {content: source.toString('utf8')});
}
const production = profile.sources.filter(s => s.role === 'production').map(s => s.path);
const receipt = {compiler: solc.version(), compiler_sha256: profile.compiler.sha256, config_sha256: profile.config_sha256,
  attempts: [], groups: [], uncompiled: [], codegen_errors: []};
const covered = new Set();

function closure(roots) {
  const todo = [...roots], reached = new Set();
  while (todo.length) {
    const name = todo.pop();
    if (reached.has(name)) continue;
    reached.add(name);
    todo.push(...plan[name]);
  }
  return [...reached].sort();
}

function compile(files, outputs, ast) {
  const selection = ast ? {'*': {'': ['ast']}} : {};
  for (const name of outputs) selection[name] = {...selection[name], '*': ['evm.bytecode.object']};
  const input = {language: 'Solidity', sources: Object.fromEntries(files.map(n => [n, sources.get(n)])),
    settings: {...profile.settings, outputSelection: selection}};
  const out = JSON.parse(solc.compile(JSON.stringify(input)));
  const errors = (out.errors || []).filter(e => e.severity === 'error').map(e => ({
    kind: e.type, file: e.sourceLocation?.file || null, message: e.message.slice(0, 420)}));
  const successful = !errors.length && (!ast || files.every(n => out.sources?.[n]?.ast));
  receipt.attempts.push({files: files.length, outputs: outputs.length, ast, success: successful,
    input_sha256: sha(JSON.stringify(input)), errors: errors.slice(0, 20)});
  return {out, successful, errors};
}

function contracts(out) {
  return Object.entries(out.contracts || {}).flatMap(([file, items]) => Object.entries(items).map(([name, contract]) => {
    const object = contract.evm.bytecode.object;
    // Unlinked bytecode may contain library placeholders. Hash the exact compiler object.
    return {file, name, object_length: object.length, object_sha256: sha(object)};
  }));
}

function retain(files, targets, output, objects, mode) {
  const blob = Buffer.from(JSON.stringify(output.sources));
  const digest = sha(blob), dest = path.join(cache, digest + '.json.gz');
  if (!fs.existsSync(dest)) fs.writeFileSync(dest, zlib.gzipSync(blob, {level: 1}));
  receipt.groups.push({files, production: targets, mode, objects, ast_sha256: digest});
  for (const n of targets) covered.add(n);
}

function trial(files, targets) {
  const all = compile(files, targets, true);
  if (all.successful) {
    retain(files, targets, all.out, contracts(all.out), 'typed');
    return true;
  }
  const blockers = new Set(all.errors.filter(e => e.file && ['ParserError', 'TypeError', 'DeclarationError',
    'SyntaxError'].includes(e.kind)).map(e => e.file));
  if (blockers.size) {
    const healthy = targets.filter(t => closure([t]).every(n => !blockers.has(n)));
    if (healthy.length && healthy.length < targets.length) trial(closure(healthy), healthy);
    return false;
  }
  const typed = compile(files, [], true);
  if (!typed.successful) return false;
  const objects = [];
  for (const target of targets) {
    const individual = compile(closure([target]), [target], false);
    if (individual.successful) objects.push(...contracts(individual.out));
    else receipt.codegen_errors.push({target, errors: individual.errors});
  }
  retain(files, targets, typed.out, objects, 'typed');
  return true;
}

if (legacy) {
  const units = profile.sources.map(u => ({unit: u.path, text: sources.get(u.path).content}));
  const {compileLegacy} = require('../../Scanner/scanner/legacy-compiler.cjs');
  const out = compileLegacy(units, profile.settings, solc);
  if (out.errors) throw Error(out.errors.join('\n'));
  const content = Object.fromEntries(units.map(s => [s.unit, s.text]));
  const bytecode = solc.compile({sources: content}, profile.settings.optimizer?.enabled ? 1 : 0);
  const objects = Object.entries(bytecode.contracts || {}).map(([id, c]) => {
    const i = id.lastIndexOf(':');
    return {file: i > -1 ? id.slice(0, i) : production[0], name: id.slice(i + 1),
      object_length: c.bytecode.length, object_sha256: sha(c.bytecode)};
  });
  receipt.attempts.push({files: units.length, outputs: production.length, ast: true, success: true, errors: []});
  retain([...sources.keys()], production, out, objects, 'legacy');
} else {
  trial([...sources.keys()], production);
  const missing = production.filter(n => !covered.has(n));
  const tried = new Set(receipt.attempts[0]?.success ? [] : [JSON.stringify([...sources.keys()].sort())]);
  for (const target of missing.sort((a, b) => closure([b]).length - closure([a]).length)) {
    if (covered.has(target)) continue;
    const files = closure([target]), key = JSON.stringify(files);
    if (tried.has(key)) continue;
    tried.add(key);
    trial(files, files.filter(n => production.includes(n) && !covered.has(n)));
  }
}
receipt.uncompiled = production.filter(n => !covered.has(n));
process.stdout.write(JSON.stringify(receipt));
