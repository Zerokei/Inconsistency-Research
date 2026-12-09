'use strict';

const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { sha } = require('../73-smt-path-feasibility/ast.cjs');
const { sourceUnit, compile, root } = require('../75-authority-slot-writes/source.cjs');
const { analyze } = require('./detector.cjs');

function run(inputs) {
  return inputs.map(({source, sha256, version, production}) => {
    const bytes = fs.readFileSync(path.resolve(root, source));
    assert.equal(sha(bytes), sha256);
    const tree = compile(version, bytes.toString('utf8'));
    if (!tree) throw Error('Failed to compile registered source: ' + source);
    const unit = sourceUnit({sha: sha256, businessTargets: production, project: sha256, cases: [],
      revisions: [], added: false, dependency_only: []}, bytes, tree, 'typed');
    const result = analyze([unit]);
    return {source: sha256, B: result.B, A: result.A.map(h => ({
      entry: h.entryName, contract: h.entryContract, entryLine: h.entryLine, status: h.status
    }))};
  });
}
if (require.main === module) {
  const raw = fs.readFileSync(process.argv[2] || path.join(__dirname, 'inputs.json'));
  if (!process.argv[2]) {
    const manifest = require('./manifest.json');
    const snapshot = fs.readFileSync(path.resolve(root, manifest.registry_snapshot));
    assert.equal(sha(snapshot), manifest.registry_snapshot_sha256);
    assert.equal(sha(require('node:zlib').gunzipSync(snapshot)), manifest.registry_sha256);
    assert.equal(sha(raw), manifest.inputs_sha256);
  }
  const rows = run(JSON.parse(raw));
  process.stdout.write(JSON.stringify(rows, null, 2) + '\n');
}
module.exports = {run};
