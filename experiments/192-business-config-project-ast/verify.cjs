'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {gunzipSync} = require('node:zlib');
const {sha, walk} = require('../73-smt-path-feasibility/ast.cjs');
const {root} = require('../75-authority-slot-writes/source.cjs');
const {analyze} = require('../190-business-config-transfers/detector.cjs');
const {compileProject} = require('./compile.cjs');
const manifest = require('./manifest.json');

const snapshot = gunzipSync(fs.readFileSync(path.join(root, manifest.registry_snapshot)));
assert.equal(sha(snapshot), manifest.registry_sha256);
const registry = JSON.parse(snapshot);
assert.equal(registry.registry_version, manifest.registry_version);

for (const target of manifest.targets) {
  const record = registry.cases.find(c => c.case_id === target.case_id);
  const directory = 'datasets/test_cases/' + target.case_id;
  assert.equal(record.directory, directory);
  const file = record.source_files.find(f => f.path === directory + '/' + target.source);
  assert.equal(file.sha256, target.source_sha256);

  const {sources, units} = compileProject(target);
  const saved = gunzipSync(fs.readFileSync(path.join(__dirname, target.contract + '.ast.json.gz')));
  assert.equal(sha(saved), target.ast_json_sha256);
  assert.equal(sha(JSON.stringify({sources}) + '\n'), target.ast_json_sha256);

  const byId = new Map();
  for (const [name, {id, ast}] of Object.entries(sources)) {
    assert.equal(ast.absolutePath, name);
    for (const n of walk(ast)) {
      assert.equal(Number(n.src.split(':')[2]), id);
      if (n.id !== undefined) {
        assert(!byId.has(n.id));
        byId.set(n.id, n);
      }
    }
  }
  for (const {ast} of Object.values(sources)) {
    for (const directive of ast.nodes.filter(n => n.nodeType === 'ImportDirective')) {
      assert.equal(byId.get(directive.sourceUnit), sources[directive.absolutePath].ast);
    }
  }
  const primary = sources[target.source_unit];
  const host = primary.ast.nodes.find(n => n.nodeType === 'ContractDefinition' && n.name === target.contract);
  const bases = host.linearizedBaseContracts.slice(1);
  assert(bases.length > 0 && bases.every(id => byId.get(id)?.nodeType === 'ContractDefinition'));
  const init = host.nodes.find(n => n.nodeType === 'FunctionDefinition' && n.name === 'initialize');
  assert(init.parameters.parameters.every(p => p.typeDescriptions.typeIdentifier));
  const initializer = init.modifiers.find(m => m.modifierName.name === 'initializer');
  const definition = byId.get(initializer.modifierName.referencedDeclaration);
  assert.equal(definition.nodeType, 'ModifierDefinition');
  assert.equal(definition.name, 'initializer');
  assert.notEqual(Number(definition.src.split(':')[2]), primary.id);

  const production = units.filter(u => !u.added);
  assert.equal(production.length, 1);
  assert.deepEqual(production[0].businessTargets, [target.contract]);
  const {B} = analyze(units);
  assert(B.every(row => row.instance === target.contract));
  console.log(target.contract, Object.keys(sources).length, 'typed source units; imported initializer resolved; detector accepted');
}
