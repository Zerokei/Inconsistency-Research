'use strict';
const { walk: trees } = require('../73-smt-path-feasibility/ast.cjs');
function* walk(node) {
  if (node?.nodeType) yield* trees(node);
}
const yulName = (node) => node?.functionName?.name;

// Recognize the fail-closed Yul shape, including the address of the storage read.
// A computed key supplied by the caller cannot establish a fixed authority.
function assemblyGate(method, block) {
  const list = block.AST?.statements || [];
  function fixedKey(node) {
    if (node?.nodeType === 'YulLiteral') return node.value;
    if (node?.nodeType === 'YulIdentifier') {
      for (const c of method.c.line) {
        const v = c.decl.get(node.name);
        if (v?.n.constant) return v.token;
      }
    }
    if (yulName(node) === 'not' && node.arguments?.length === 1) {
      const inner = fixedKey(node.arguments[0]);
      if (inner) return 'not(' + inner + ')';
    }
  }
  // Any earlier instruction could change the value, return, or shadow a Solidity constant.
  const check = list[0];
  if (check?.nodeType !== 'YulIf' || yulName(check.condition) !== 'iszero') return null;
  const eq = check.condition.arguments[0];
  if (yulName(eq) !== 'eq') return null;
  const body = check.body.statements.map((s) => yulName(s.expression));
  if (body.at(-1) !== 'revert' || body.slice(0, -1).some((x) => x !== 'mstore')) return null;
  for (const [caller, load] of [eq.arguments, [...eq.arguments].reverse()]) {
    if (yulName(caller) !== 'caller' || yulName(load) !== 'sload') continue;
    const key = fixedKey(load.arguments[0]);
    if (key) return 'yul:' + method.c.k + '@' + key;
  }
  return null;
}

function lifecycleIndex(methods, lookup, findMethod) {
  const facts = new Map(),
    writes = new Map();
  const boolean = (v) => v?.n.typeName?.name === 'bool';
  const isTrue = (n) => n?.nodeType === 'Literal' && n.value === 'true';
  const isFalse = (n) => n?.nodeType === 'Literal' && n.value === 'false';
  function offSlot(method, node, locals) {
    if (node?.nodeType === 'UnaryOperation' && node.operator === '!')
      return lookup(method, node.subExpression, locals);
    if (node?.nodeType === 'BinaryOperation' && ['==', '!='].includes(node.operator)) {
      for (const [a, b] of [
        [node.leftExpression, node.rightExpression],
        [node.rightExpression, node.leftExpression],
      ]) {
        if (node.operator === '==' ? isFalse(b) : isTrue(b)) return lookup(method, a, locals);
      }
    }
    return null;
  }
  for (const m of methods) {
    const locals = new Map(m.params.map((n) => [n.name, true]));
    for (const n of walk(m.n.body))
      if (n.nodeType === 'VariableDeclaration') locals.set(n.name, true);
    const conditions = new Map(),
      consumes = new Map(),
      helpers = new Set();
    for (const n of walk(m.n.body)) {
      if (n.nodeType === 'FunctionCall') {
        const h = findMethod(m, n.expression, n.arguments.length);
        if (h && h !== m) helpers.add(h);
      }
      const cond =
        n.nodeType === 'IfStatement'
          ? n.condition
          : n.nodeType === 'FunctionCall' && ['require', 'assert'].includes(n.expression?.name)
            ? n.arguments[0]
            : null;
      for (const part of walk(cond)) {
        const v = lookup(m, part, locals);
        if (v && (boolean(v) || /^uint/.test(v.n.typeName?.name || '')))
          conditions.set(v.token, [m.u.sha, m.u.lineAt(part)]);
      }
      const lhs =
        n.nodeType === 'Assignment'
          ? n.leftHandSide
          : n.nodeType === 'UnaryOperation' && ['++', '--', 'delete'].includes(n.operator)
            ? n.subExpression
            : null;
      for (const target of lhs?.nodeType === 'TupleExpression'
        ? [...walk(lhs)].filter((x) => x.nodeType === 'Identifier')
        : [lhs]) {
        const varInfo = lookup(m, target, locals);
        if (!varInfo) continue;
        const entries = writes.get(varInfo.token) || [];
        entries.push({ m, node: n, opens: !isTrue(n.rightHandSide) });
        writes.set(varInfo.token, entries);
        if (
          n.nodeType === 'Assignment' &&
          n.operator === '=' &&
          (isTrue(n.rightHandSide) || /^uint/.test(varInfo.n.typeName?.name || ''))
        )
          consumes.set(varInfo.token, [m.u.sha, m.u.lineAt(n)]);
      }
    }
    let prelude = true;
    const guaranteed = new Set();
    for (const statement of m.n.body?.statements || []) {
      const call = statement.expression;
      if (
        statement.nodeType === 'ExpressionStatement' &&
        call?.nodeType === 'FunctionCall' &&
        ['require', 'assert'].includes(call.expression?.name) &&
        !findMethod(m, call.expression, call.arguments.length)
      ) {
        const flag = offSlot(m, call.arguments[0], locals);
        if (prelude && boolean(flag)) guaranteed.add(flag.token);
      } else if (statement.nodeType !== 'PlaceholderStatement') prelude = false;
    }
    facts.set(m, { conditions, consumes, helpers, guaranteed });
  }
  const cache = new Map();
  function modifierPhases(root) {
    if (cache.has(root)) return cache.get(root);
    const visible = new Set(),
      pending = [];
    for (const inv of root.n.modifiers || []) {
      const h = findMethod(root, inv.modifierName, inv.arguments?.length || 0, true);
      if (h) pending.push(h);
    }
    for (let i = 0; i < pending.length; i++) {
      const m = pending[i];
      if (visible.has(m)) continue;
      visible.add(m);
      for (const h of facts.get(m).helpers) pending.push(h);
    }
    const conditions = new Map(),
      consumes = new Map();
    for (const m of visible) {
      for (const [k, v] of facts.get(m).conditions) conditions.set(k, v);
      for (const [k, v] of facts.get(m).consumes) consumes.set(k, v);
    }
    const hints = [...conditions]
      .filter(([slot]) => consumes.has(slot))
      .map(([slot, check]) => ({ slot, check, consume: consumes.get(slot) }));
    cache.set(root, hints);
    return hints;
  }
  return function phase(root, writer, node, role) {
    const f = facts.get(writer),
      pre = new Set(f.guaranteed);
    for (const inv of writer.n.modifiers || []) {
      const h = findMethod(writer, inv.modifierName, inv.arguments?.length || 0, true);
      if (h) for (const s of facts.get(h).guaranteed) pre.add(s);
    }
    // A proven single-use prefix must consume the tested flag on the straight-line path to THIS write.
    const statements = writer.n.body?.statements || [];
    const writeIndex = statements.findIndex((s) => s.expression === node);
    if (writeIndex >= 0)
      for (const s of statements.slice(0, writeIndex)) {
        const a = s.expression;
        if (a?.nodeType !== 'Assignment' || a.operator !== '=' || !isTrue(a.rightHandSide))
          continue;
        const flag = lookup(writer, a.leftHandSide, new Map());
        if (!flag || !pre.has(flag.token)) continue;
        if (!writes.get(flag.token)?.every((w) => !w.opens)) continue;
        const competing = (writes.get(role.token) || []).some(
          (w) => w.m !== writer || w.node !== node
        );
        const related = methods.filter(
          (m) => m.c.line.includes(role.c) || writer.c.line.includes(m.c)
        );
        const opaque = related.some(
          (m) =>
            m.n.body &&
            [...walk(m.n.body)].some(
              (n) => n.nodeType === 'InlineAssembly' || n.memberName === 'delegatecall'
            )
        );
        const typed = ['pinned_typed', 'typed'].includes(writer.u.mode);
        const incompleteBases = writer.c.line.some(
          (c) => c.bases.length !== c.n.baseContracts.length || c.n.abstract
        );
        return {
          kind:
            role.n.value || competing || opaque || !typed || incompleteBases
              ? 'one_shot_prior_unknown'
              : 'first_in_visible_instance',
          consume: [writer.u.sha, writer.u.lineAt(a)],
        };
      }
    const hints = modifierPhases(root);
    return hints.length ? { kind: 'phase_hint', checks: hints } : null;
  };
}
module.exports = { assemblyGate, lifecycleIndex };
