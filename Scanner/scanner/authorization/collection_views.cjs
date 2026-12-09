'use strict';
const {formals, type} = require('../rules/218-model.cjs');

const queries = [
  ['owner', 'ownerOf(uint256)', 'address'],
  ['balance', 'balanceOf(address)', 'uint256'],
  ['approved', 'getApproved(uint256)', 'address'],
  ['operators', 'isApprovedForAll(address,address)', 'bool'],
];

// Resolve the observably returned storage cell on this host, including internal getters.
// A computed value, ambiguous return or external source cannot name an authority table.
function collectionViews(host, model, extract) {
  const methods = queries.map(([, sig]) => model.method(host, sig));
  if (methods.some(fn => !fn?.body)) return null;
  const views = {};
  for (const [i, [name, , result]] of queries.entries()) {
    const fn = methods[i];
    if (!(fn.constant || ['view', 'pure'].includes(fn.stateMutability)) ||
        !['public', 'external'].includes(fn.visibility) ||
        fn.returnParameters.parameters.length !== 1 || type(fn.returnParameters.parameters[0]) !== result) return null;
    const {engine, raw} = extract(fn);
    if (raw.bounds.truncated || raw.unresolved.length || engine.incomplete ||
        raw.frames.some(f => !['internal','entry','library_internal','modifier'].includes(f.kind)) ||
        raw.effects.some(e => e.storage)) return null;
    let ref = engine.outputRefs.get(raw.entry.frame);
    const fields = [];
    while (engine.nodes[ref]?.[0] === 'field') {
      fields.unshift(engine.nodes[ref][2]);
      ref = engine.nodes[ref][1];
    }
    for (const p of [...formals(fn)].reverse()) {
      const node = engine.nodes[ref];
      const index = node && engine.nodes[node[2]];
      if (node?.[0] !== 'index' || index?.[0] !== 'arg' || index[1] !== 'parameter:' + p.id) return null;
      ref = node[1];
    }
    if (engine.nodes[ref]?.[0] !== 'state') return null;
    views[name] = {slot:engine.nodes[ref][1], fields};
  }
  return views;
}
module.exports = {collectionViews};
