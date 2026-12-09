"use strict";
const { walk, span } = require("../73-smt-path-feasibility/ast.cjs");

// All views belong to one compiler invocation. Syntax-only views are single files.
function indexSources(views) {
  const methods = [],
    declarations = new Map(),
    slots = new Map();
  for (const u of views) {
    for (const c of u.tree.nodes.filter(
      (n) => n.nodeType === "ContractDefinition",
    )) {
      for (const n of c.nodes) {
        const d = { u, c, n };
        // These are direct contract members; parse-only solc leaves stateVariable false.
        if (n.nodeType === "VariableDeclaration") slots.set(n.id, d);
        if (
          ["FunctionDefinition", "ModifierDefinition"].includes(n.nodeType) &&
          n.body
        ) {
          methods.push(d);
          declarations.set(n.id, d);
        }
      }
    }
  }
  const scope = new Map();
  for (const m of methods) {
    const locals = new Set(
      [...walk(m.n)]
        .filter((n) => n.nodeType === "VariableDeclaration")
        .map((n) => n.name),
    );
    scope.set(m, locals);
  }
  function state(m, expr) {
    if (!expr) return;
    if (expr.nodeType !== "Identifier") return;
    if (m.u.typed) return slots.get(expr.referencedDeclaration);
    if (scope.get(m).has(expr.name)) return;
    return [...slots.values()].find(
      (d) => d.c === m.c && d.n.name === expr.name,
    );
  }
  function resolve(m, invocation) {
    const mod = invocation.nodeType === "ModifierInvocation";
    const e = mod ? invocation.modifierName : invocation.expression;
    if (!e) return;
    // Do not treat an arbitrary external receiver as the local instance.
    if (
      !mod &&
      e.nodeType === "MemberAccess" &&
      e.expression?.name !== "super" &&
      !/^type\((contract|library) /.test(
        e.expression?.typeDescriptions?.typeString || "",
      )
    )
      return;
    if (m.u.typed) return declarations.get(e.referencedDeclaration);
    if (
      !["Identifier", "IdentifierPath", "UserDefinedTypeName"].includes(
        e.nodeType,
      )
    )
      return;
    const matches = methods.filter(
      (d) =>
        d.c === m.c &&
        d.n.name === (e.name || e.namePath) &&
        (d.n.nodeType === "ModifierDefinition") === mod &&
        d.n.parameters.parameters.length ===
          (invocation.arguments || []).length,
    );
    if (matches.length === 1) return matches[0];
  }
  const calls = new Map(),
    applied = new Map();
  for (const m of methods) {
    const next = new Set();
    for (const node of walk(m.n)) {
      if (!["ModifierInvocation", "FunctionCall"].includes(node.nodeType))
        continue;
      const d = resolve(m, node);
      if (!d) continue;
      next.add(d);
      if (node.nodeType === "ModifierInvocation") {
        if (!applied.has(d)) applied.set(d, []);
        applied.get(d).push(m);
      }
    }
    calls.set(m, next);
  }
  function reachable(root) {
    const seen = new Set([root]);
    for (const m of seen) for (const next of calls.get(m)) seen.add(next);
    return seen;
  }
  function loc(m, node = m.n) {
    return {
      file: m.u.file,
      sha256: m.u.sha,
      contract: m.c.name,
      name: m.n.name,
      line: m.u.lineAt(node),
    };
  }
  function header(m) {
    const len = span(m.n.body)[0] - span(m.n)[0];
    return {
      ...loc(m),
      signature: Buffer.from(m.u.text(m.n)).subarray(0, len).toString().trim(),
    };
  }
  function readsSender(m, expr, seen = new Set()) {
    for (const n of walk(expr)) {
      if (
        n.nodeType === "MemberAccess" &&
        n.memberName === "sender" &&
        n.expression?.name === "msg"
      )
        return true;
      if (n.nodeType !== "FunctionCall") continue;
      const helper = resolve(m, n);
      if (!helper || seen.has(helper)) continue;
      // Only inline simple accessors for recognizing the sender in a predicate.
      const [ret] = helper.n.body.statements;
      if (
        helper.n.body.statements.length === 1 &&
        ret.nodeType === "Return" &&
        readsSender(helper, ret.expression, new Set([...seen, helper]))
      )
        return true;
    }
    return false;
  }
  const guards = new Map();
  for (const m of methods) {
    for (const n of walk(m.n.body)) {
      let cond;
      if (n.nodeType === "IfStatement") cond = n.condition;
      if (
        n.nodeType === "FunctionCall" &&
        ["require", "assert"].includes(n.expression?.name)
      )
        cond = n.arguments[0];
      if (!cond || !readsSender(m, cond)) continue;
      const vars = new Set(
        [...walk(cond)].map((expr) => state(m, expr)).filter(Boolean),
      );
      for (const slot of vars) {
        if (!guards.has(slot)) guards.set(slot, []);
        guards.get(slot).push({ m, n, cond });
      }
    }
  }
  const describe = require("./configuration.cjs").indexConfiguration(methods, state, loc);
  function enrich(site) {
    const hits = methods.filter(
      (d) =>
        d.u.sha === site.sha &&
        d.c.name === site.contract &&
        d.n.name === site.fn &&
        d.u.lineAt(d.n) === site.line,
    );
    if (hits.length !== 1)
      throw Error("Ambiguous or missing entry: " + site.taskKey);
    const entry = hits[0],
      reachableMethods = reachable(entry),
      written = new Map();
    for (const m of reachableMethods) {
      for (const n of walk(m.n.body)) {
        if (n.nodeType !== "Assignment") continue;
        const slot = state(m, n.leftHandSide);
        if (!slot || !guards.has(slot)) continue;
        if (!written.has(slot)) written.set(slot, []);
        written.get(slot).push({ ...loc(m, n), source: m.u.text(n) });
      }
    }
    const dependencies = [...reachableMethods]
      .filter((m) => m.u !== entry.u)
      .map((m) => ({ ...loc(m), source: m.u.text(m.n) }));
    const consumers = new Map();
    function consumer(m) {
      if (!consumers.has(m))
        consumers.set(m, { ...header(m), source: m.u.text(m.n) });
      return loc(m);
    }
    const usage = [...written].map(([s, writes]) => ({
      slot: { ...loc(s), name: s.n.name },
      writes,
      conditions: guards.get(s).map(({ m, n, cond }) => ({
        ...loc(m, n),
        predicate: m.u.text(cond),
        declared_in: consumer(m),
        modifier_users: (applied.get(m) || []).map(consumer),
      })),
    }));
    return {
      configuration_writes: describe(entry, reachableMethods),
      resolution: entry.u.typed
        ? "compiler_declarations"
        : "same_declaration_syntax",
      dependencies,
      state_uses: usage,
      consumers: [...consumers.values()],
    };
  }
  return enrich;
}
module.exports = { indexSources };
