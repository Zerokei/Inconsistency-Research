'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { sha } = require('../73-smt-path-feasibility/ast.cjs');
const { compile, root, sourceUnit } = require('../75-authority-slot-writes/source.cjs');
const baseline = path.join(__dirname,'../181-business-config-e2e');

function entryFacts(u, version, instance, line, name) {
  const contracts = u.tree.nodes.filter(n => n.nodeType === 'ContractDefinition');
  const host = contracts.find(c => c.name === instance);
  const found = contracts.filter(c => host.linearizedBaseContracts.includes(c.id))
    .flatMap(c => c.nodes.filter(n => n.nodeType === 'FunctionDefinition' && n.name === name
      && u.lineAt(n) === line).map(n => [c,n]));
  assert.equal(found.length, 1, 'ambiguous or missing compiled entry');
  const [[c,f]] = found;
  assert.ok(f.kind || typeof f.isConstructor === 'boolean', 'compiler did not classify function');
  return {solc:version, production_contract:host.name, declaring_contract:c.name,
    name:f.name, kind:f.kind || (f.isConstructor ? 'constructor' : f.isFallback ? 'fallback' : 'function'),
    visibility:f.visibility, is_constructor:f.kind ? f.kind === 'constructor' : f.isConstructor};
}

function build() {
  // Verify the unchanged source-to-packet stage before adding independent compiler facts.
  require('node:child_process').execFileSync(process.execPath, [path.join(baseline,'build.cjs')]);
  const tasks = JSON.parse(fs.readFileSync(path.join(baseline,'inputs.json')));
  const inventory = require('../181-business-config-e2e/inventory.json');
  for (const input of require('../180-business-config-address/inputs.json')) {
    const bytes = fs.readFileSync(path.resolve(root,input.source));
    assert.equal(sha(bytes), input.sha256);
    const tree = compile(input.version,bytes.toString('utf8'));
    assert.ok(tree);
    const u = sourceUnit({sha:input.sha256},bytes,tree,'typed');
    for (const row of inventory.filter(r => r.source === input.sha256)) {
      tasks[row.key].compiler_entry = entryFacts(u,input.version,row.instance,row.entryLine,row.entry);
    }
  }
  assert.ok(Object.values(tasks).every(t => t.compiler_entry));
  return tasks;
}
if (require.main === module) {
  const bytes = JSON.stringify(build(),null,2)+'\n';
  const p = path.join(__dirname,'inputs.json');
  if (process.argv[2] === '--freeze' && !fs.existsSync(p)) fs.writeFileSync(p,bytes,{flag:'wx'});
  else assert.equal(sha(fs.readFileSync(p)),sha(bytes));
}
module.exports = {entryFacts};
