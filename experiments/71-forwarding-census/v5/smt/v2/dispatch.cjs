'use strict';

const { callable, walk } = require('../../../../73-smt-path-feasibility/ast.cjs');

const internalType = (head) => head?.typeDescriptions?.typeIdentifier?.startsWith('t_function_internal');
const indexes = new WeakMap();

function contracts(ctx) {
  if (indexes.has(ctx)) return indexes.get(ctx);
  const all = [...ctx.byId.values()].filter((n) => n.nodeType === 'ContractDefinition');
  const lexical = new Map();
  for (const contract of all) for (const n of walk(contract)) lexical.set(n.id, contract);
  const concrete = all.filter((n) => n.contractKind === 'contract' && !n.abstract &&
    n.fullyImplemented !== false && Array.isArray(n.linearizedBaseContracts));
  const index = { concrete, lexical };
  indexes.set(ctx, index);
  return index;
}

function receivers(spots) {
  const result = [];
  for (let start = 0; start < spots.length;) {
    const ctx = spots[start].ctx;
    let end = start + 1;
    while (end < spots.length && spots[end].ctx === ctx && !spots[end - 1].frame.dispatch &&
      internalType(callable(spots[end - 1].site))) end++;
    const group = spots.slice(start, end);
    const owners = group.filter((s) => s.owner.contractKind === 'contract').map((s) => s.owner.id);
    const edge = spots[start - 1]?.frame.dispatch;
    const candidates = owners.length ? contracts(ctx).concrete.filter((n) =>
      owners.every((id) => n.linearizedBaseContracts.includes(id)) &&
      (!edge?.implementation_contract || n.name === edge.implementation_contract)) : [];
    const contract = candidates.length === 1 ? candidates[0] : null;
    for (const spot of group) result.push({ contract, edge, spot });
    start = end;
  }
  return result;
}

function overrides(ctx, candidate, targetId, field, seen = new Set()) {
  if (candidate.id === targetId) return true;
  if (seen.has(candidate.id)) return false;
  seen.add(candidate.id);
  return (candidate[field] || []).some((id) => {
    const base = ctx.byId.get(id);
    return id === targetId || (base && overrides(ctx, base, targetId, field, seen));
  });
}

function sameSignature(left, right) {
  const signature = (n) => n.parameters?.parameters.map((p) => p.typeDescriptions?.typeIdentifier).join(',');
  // Same-name modifier overloads are not valid Solidity declarations.
  return left.nodeType === 'ModifierDefinition' || signature(left) === signature(right);
}

function resolve(ctx, ref, node, receiver) {
  const decl = ctx.byId.get(ref?.referencedDeclaration);
  if (!decl || !['FunctionDefinition', 'ModifierDefinition'].includes(decl.nodeType)) return null;
  const modifier = decl.nodeType === 'ModifierDefinition';
  const isSuper = ref.nodeType === 'MemberAccess' && ref.expression?.name === 'super';
  const dynamic = isSuper || (decl.virtual &&
    (modifier ? !ref.name?.includes('.') : ref.nodeType === 'Identifier'));
  if (!dynamic) return decl.body ? { decl } : null;
  const runtime = receiver?.contract;
  const { lexical } = contracts(ctx);
  const lineage = runtime?.linearizedBaseContracts;
  if (!lineage?.includes(lexical.get(decl.id)?.id)) return null;
  const start = isSuper ? lineage.indexOf(lexical.get(node.id)?.id) + 1 : 0;
  if (isSuper && start <= 0) return null;
  // A super reference starts after the lexical owner. An unqualified call
  // starts at the concrete receiver and follows compiler-recorded overrides.
  const field = modifier ? 'baseModifiers' : 'baseFunctions';
  const family = [decl, ...(decl[field] || []).map((id) => ctx.byId.get(id)).filter(Boolean)];
  for (const id of lineage.slice(start)) {
    const owner = ctx.byId.get(id);
    if (!owner) return null;
    const members = owner.nodes.filter((n) => n.nodeType === decl.nodeType && n.name === decl.name);
    const choices = members.filter((n) => family.some((root) => overrides(ctx, n, root.id, field)));
    if (choices.length === 1) return choices[0].body ? { decl: choices[0], runtime } : null;
    if (choices.length || members.some((n) => sameSignature(n, decl))) return null;
  }
  return null;
}

module.exports = { resolve, receivers, internalType };
