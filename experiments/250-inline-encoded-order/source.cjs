'use strict';

const fs = require('node:fs');
const assert = require('node:assert/strict');
const {sha} = require('../73-smt-path-feasibility/ast.cjs');
const {compile, sourceUnit} = require('../75-authority-slot-writes/source.cjs');
const {index, signature} = require('../218-function-semantics/model.cjs');
const {extract} = require('../218-function-semantics/engine.cjs');
const old = require('../224-encoded-payment-ir/encoded-pull.cjs');
const revised = require('./encoded-pull.cjs');
const {sourceView, declarationIndex, withFunctionDeclarations} =
  require('../_shared/src/detection/function_declarations.cjs');
const manifest = require('./manifest.json');
const raw = fs.readFileSync(manifest.source);
assert.equal(sha(raw), manifest.source_sha256);
const build = require('../17-generic-expansion-validation/environment/solcjs-exact/0.8.1').version();
assert.equal(build, manifest.compiler);
const tree = compile(build.split('+')[0], raw.toString('utf8'));
assert.ok(tree);
if (process.argv[2] === 'bind') {
  const packet = JSON.parse(fs.readFileSync(0, 'utf8'));
  const compiled = {index:declarationIndex(tree, raw, build), view:sourceView(raw)};
  const sources = new Map(packet.documents.map(doc => {
    assert.ok(manifest.source_sha256.startsWith(doc.file));
    return [doc.file, compiled];
  }));
  process.stdout.write(JSON.stringify(withFunctionDeclarations(packet, sources)));
} else {
  const unit = sourceUnit({sha:manifest.source_sha256}, raw, tree, 'typed');
  const host = index([unit]).contracts.find(c => c.name === manifest.host);
  const entry = host.nodes.find(n => n.nodeType === 'FunctionDefinition' && n.body &&
    n.name === manifest.entry && unit.lineAt(n) === manifest.line);
  const ir = extract([unit], {contract:host.name, declaring_contract:host.name, function:entry.name,
    signature:signature(entry), source_sha256:unit.sha}, require('../220-direct-debit/manifest.json').bounds);
  const original = old.addEncodedPulls(ir, [unit]);
  const extended = revised.addEncodedPulls(ir, [unit]);
  assert.deepEqual(revised.addEncodedPulls(extended, [unit]), extended);
  process.stdout.write(JSON.stringify({original, extended}));
}
