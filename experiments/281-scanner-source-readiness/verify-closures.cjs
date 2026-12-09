'use strict';
// Replay one successful Standard JSON input per registered production/dependency file.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {gunzipSync} = require('node:zlib');
const {compiler} = require('../73-smt-path-feasibility/ast.cjs');
const root = path.resolve(__dirname, '../..');
const read = name => fs.readFileSync(path.resolve(root, name));
const hash = bytes => createHash('sha256').update(bytes).digest('hex');
const json = file => JSON.parse(file.endsWith('.gz') ? gunzipSync(read(file)) : read(file));
const inventory = json(path.join(__dirname, 'cases.json'));
const evidence = json(path.join(__dirname, 'formal-evidence.json.gz'));
const rows = new Map(evidence.rows.map(row => [row.registered_source, row]));

function compileEntry(file) {
  const row = rows.get(file.path);
  const registered = read(file.path);
  assert.equal(hash(registered), row.source_sha256);
  const attempt = [row.baseline, ...row.attempts].filter(Boolean)
    .find(a => (a.compile || a).status === 'typed_ast_verified');
  assert.ok(attempt, file.path);
  const expected = attempt.compile || attempt;
  const entry = attempt.entrypoint || file.unit;
  let sources = {}, settings = {};
  if (attempt.archive) {
    assert.equal(hash(read(attempt.archive)), attempt.archive_sha256);
    const doc = attempt.json_path.reduce((part, key) => part[key], json(attempt.archive));
    sources = doc.sources;
    settings = doc.settings || {remappings: doc.remappings || []};
  } else if (attempt.files) {
    for (const f of attempt.files) {
      const bytes = read(f.provider || path.join(attempt.source_dir, f.path));
      sources[f.path] = {content: bytes.toString('utf8')};
    }
    settings = {...attempt.compiler_settings, remappings: attempt.remappings || []};
  } else {
    sources[entry] = {content: registered.toString('utf8')};
  }
  for (const f of attempt.files || []) assert.equal(hash(sources[f.path].content), f.sha256, f.path);
  assert.equal(hash(sources[entry].content), file.sha256, file.path);
  const solc = compiler(expected.version.split('+')[0]);
  assert.equal(solc.version(), expected.version);
  const input = JSON.stringify({language:'Solidity', sources,
    settings:{...settings, outputSelection:{'*':{'':['ast']}}}});
  const out = JSON.parse(solc.compileStandardWrapper ? solc.compileStandardWrapper(input) : solc.compile(input));
  assert.deepEqual((out.errors || []).filter(e => e.severity === 'error'), [], file.path);
  assert.equal(Object.keys(sources).length, expected.input_unit_count);
  for (const name of Object.keys(sources)) assert.ok(out.sources[name]?.ast, name);
}

let cases = 0, files = 0;
for (const c of inventory.cases.filter(c => c.layer === 'test_cases')) {
  for (const f of c.sources) {
    compileEntry(f);
    files++;
  }
  cases++;
}
console.log(JSON.stringify({cases, files, status: 'typed_ast_verified'}));
