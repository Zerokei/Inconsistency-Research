'use strict';
// Local Task Builder → source proof → Decider input. No transport in this stage.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { sha } = require('../73-smt-path-feasibility/ast.cjs');
const { compile, sourceUnit, root } = require('../75-authority-slot-writes/source.cjs');
const { evaluate } = require('./checker.cjs');
const read = (file) => JSON.parse(fs.readFileSync(file));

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
function fromSource(source, state) {
  const units = read(path.resolve(__dirname, '../183-business-config-corpus/units.json'));
  const meta = units.find((u) => u.sha === source);
  if (!meta) throw Error('unknown source');
  assert.equal(meta.version, state.compiler_entry.solc);
  assert.ok(meta.production.includes(state.compiler_entry.production_contract));
  const raw = fs.readFileSync(path.join(root, meta.path));
  assert.equal(sha(raw), meta.sha);
  const unit = sourceUnit(meta, raw, compile(meta.version, raw.toString()), 'typed');
  return enrich(state, unit);
}
if (require.main === module) {
  const { source, state } = JSON.parse(fs.readFileSync(0, 'utf8'));
  process.stdout.write(JSON.stringify(fromSource(source, state)) + '\n');
}
module.exports = { enrich, fromSource };
