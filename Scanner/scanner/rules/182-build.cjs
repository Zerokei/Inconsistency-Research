const assert=require('node:assert/strict');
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

module.exports={entryFacts};
