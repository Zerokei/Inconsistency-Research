const assert=require('node:assert/strict');
const { evaluate } = require('./187-checker.cjs');
function enrich(state, unit) {
  const host = unit.tree?.nodes.find(
    (n) =>
      n.nodeType === 'ContractDefinition' && n.name === state.compiler_entry.production_contract,
  );
  const def = unit.tree?.nodes.find(
    (n) =>
      n.nodeType === 'ContractDefinition' && n.name === state.compiler_entry.declaring_contract,
  );
  const entry = def?.nodes.find(
    (n) =>
      n.nodeType === 'FunctionDefinition' &&
      n.name === state.entry[2] &&
      unit.lineAt(n) === state.entry[1],
  );
  assert.equal(unit.sha.slice(0, 12), state.entry[0]);
  if (host && def && !host.linearizedBaseContracts.includes(def.id))
    throw Error('incompatible declaring contract');
  const checks = state.relations.map((r) => ({
    field: r.field,
    write: r.write,
    origin: r.origin,
    ...evaluate(unit, host, entry, r),
  }));
  return { ...state, source_proofs: checks };
}
module.exports={enrich};
