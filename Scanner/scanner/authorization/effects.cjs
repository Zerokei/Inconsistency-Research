'use strict';
// A lossless reference to the original source spans accompanies each projected fact.
const model = require('../rules/218-model.cjs');
const {walk} = require('../rules/73-ast.cjs');
function compact(ir, m, names) {
  const fnum = s => s ? Number(s.split(':')[1]) : 0;
  const conditions = xs => (xs || []).map(fnum);
  const location = a => a ? [names.get(a.source_sha256), a.start_line, a.end_line, a.start_byte, a.end_byte] : null;
  const values = [null], intern = new Map();
  function value(v) {
    if (!v) return 0;
    const x = {k: v.kind, s: v.text};
    if (v.origins?.length) x.o = v.origins;
    if (v.declaration_id != null) x.d = v.declaration_id;
    if (v.return_frame) x.r = fnum(v.return_frame);
    if (v.external_frame) x.e = fnum(v.external_frame);
    if (v.operands) { x.op = v.operator; x.x = v.operands.map(value); }
    if (v.alternatives?.length) x.alt = v.alternatives.map(a => [conditions(a.conditions), value(a.value)]);
    if (v.display_truncated || v.origin_precision === 'conservative') x.imprecise = true;
    const k = JSON.stringify(x);
    if (!intern.has(k)) { intern.set(k, values.length); values.push(x); }
    return intern.get(k);
  }
  const frames = [null, ...ir.frames.map(f => ({k: f.kind, n: f.declaration?.signature || '', owner: f.declaration?.contract || '',
    p: fnum(f.parent), at: value(f.execution_address), sender: value(f.sender), recv: value(f.receiver),
    args: f.arguments.map(value), formals: f.bindings.map(b => b.parameter), line: location(f.callsite),
    def: location(f.declaration?.evidence), out: value(f.return_value), start: conditions(f.conditions),
    ...(f.success_conditions !== undefined && {end: f.success_conditions === null ? null : conditions(f.success_conditions)})}))];
  const conds = [null, ...ir.conditions.map(c => ({k: c.kind, v: value(c.predicate), yes: c.holds, at: location(c.evidence),
    f: fnum(c.frame), ...(c.alternatives && {or: c.alternatives.map(conditions)})}))];
  const effects = [];
  for (const [i, e] of ir.effects.entries()) {
    if (e.kind === 'event' && !['Transfer', 'Approval'].includes(e.name)) continue;
    const o = {i, k: e.kind, f: fnum(e.frame), c: conditions(e.conditions), at: location(e.evidence)};
    if (e.implementation_scope === 'conditional_compiled_body') o.conditional = true;
    if (e.outcome === 'attempt_caught') o.caught = true;
    if (e.storage) {
      const root = e.storage.root;
      o.slot = {id: root.declaration_id, name: root.name, owner: root.contract, type: root.type,
        seg: e.storage.segments.map(a => a.kind === 'index' ? [a.key_type, value(a.key)] : ['field', a.name])};
      o.op = e.operation;
      o.ledger = e.ledger?.role || null;
    }
    if (e.kind === 'issuance' && e.basis_effects) o.creditEffect = fnum(e.basis_effects[0]) - 1;
    if (e.method || e.name) o.method = e.method || e.name;
    if (e.dispatch) o.dispatch = e.dispatch;
    if (e.fixedDispatch) o.fixedDispatch = true;
    if (e.dispatchOperand) o.dispatchOperand = value(e.dispatchOperand);
    if (e.family) o.family = e.family;
    for (const key of ['target','from','to','receiver','asset','operator','owner','spender','caller','amount','quantity',
      'assets','vault','share_receiver','shares','token_id','third_argument','amount_or_token_id','execution_address',
      'delta','value','return_value','approved_address','approved','debit_amount','credit_amount']) {
      if (e[key] && typeof e[key] === 'object') o[key] = value(e[key]);
    }
    if (e.arguments) o.args = e.arguments.map(value);
    effects.push(o);
  }
  return {params: ir.parameters.map(p => [p.declaration_id, p.index, p.name, p.type]), values, frames, conds, effects,
    limits: ir.bounds, unknown: [...new Set(ir.unresolved.map(x => x.reason))].sort()};
}

function declarations(m, hosts) {
  const state = {};
  const ledgers = new Set();
  // A mapping read by a typed public balance getter is relevant even when its name is non-standard.
  for (const host of hosts) {
    const getter = m.method(host, 'balanceOf(address)');
    if (!getter?.body) continue;
    for (const node of walk(getter.body)) {
      const decl = m.declarations.get(node.referencedDeclaration);
      if (decl?.stateVariable && /^mapping\(address => uint/.test(model.type(decl))) ledgers.add(decl.id);
    }
  }
  for (const decl of m.declarations.values()) if (decl.stateVariable) {
    state[decl.id] = {name: decl.name, owner: m.owners.get(decl.id)?.name, type: model.type(decl),
      ...(decl.constant && decl.value && {constant: m.text(decl.value).slice(0, 140)}),
      ...(m.ledgers.has(decl.id) ? {ledger: m.ledgers.get(decl.id).role} : ledgers.has(decl.id) ? {ledger: 'balance_getter'} : {})};
  }
  return state;
}
module.exports = {compact, declarations};
