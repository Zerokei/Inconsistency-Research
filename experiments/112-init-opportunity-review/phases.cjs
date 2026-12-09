"use strict";

const { sha, walk } = require("../73-smt-path-feasibility/ast.cjs");

const dependencies = (unit, node) => unit.dependency_only.some(
  ({ start_line, end_line }) => start_line <= unit.lineAt(node) && unit.lineAt(node) <= end_line,
);

function publicEntry(unit, method) {
  const { c, n } = method;
  return n.nodeType === "FunctionDefinition" &&
    ["public", "external"].includes(n.visibility) &&
    !["view", "pure"].includes(n.stateMutability) &&
    n.kind !== "constructor" && !n.isConstructor && n.name !== c.name &&
    c.contractKind !== "library" && !dependencies(unit, n);
}

function guardExpression(node) {
  if (node.nodeType === "IfStatement") return node.condition;
  if (node.nodeType === "FunctionCall" && ["require", "assert"].includes(node.expression?.name))
    return node.arguments[0];
}

function writeTarget(node) {
  if (node.nodeType === "Assignment") return node.leftHandSide;
  if (node.nodeType === "UnaryOperation" && ["delete", "++", "--"].includes(node.operator))
    return node.subExpression;
}

function literal(node) {
  return node?.nodeType === "Literal" ||
    (node?.nodeType === "FunctionCall" && node.kind === "typeConversion" &&
      node.arguments.length === 1 && node.arguments[0].nodeType === "Literal");
}

function indexPhases(unit) {
  if (!["typed", "pinned_typed"].includes(unit.mode)) return () => null;

  const methods = new Map();
  const slots = new Map();
  for (const c of unit.tree.nodes.filter((node) => node.nodeType === "ContractDefinition")) {
    for (const n of c.nodes) {
      if (n.nodeType === "VariableDeclaration" && /^bool$|^address(?: payable)?$|^u?int\d*$/.test(n.typeName?.name || ""))
        slots.set(n.id, { c, n });
      if (["FunctionDefinition", "ModifierDefinition"].includes(n.nodeType) && n.body)
        methods.set(n.id, { c, n, guards: [], writes: [], calls: [] });
    }
  }
  const within = (root, c) => c === root || (root.linearizedBaseContracts || []).includes(c.id);
  const slotOf = (node) => node?.nodeType === "Identifier" ? slots.get(node.referencedDeclaration) : undefined;
  const location = (c, n) => ({
    contract: c.name,
    line: unit.lineAt(n),
    source: unit.text(n),
  });
  const id = (c, n) => sha(JSON.stringify([unit.sha, c.name, n.src])).slice(0, 24);

  function guardSlots(expression, parameterIds) {
    const found = new Set();
    for (const n of walk(expression)) {
      const scalar = slotOf(n);
      if (scalar?.n.typeName.name === "bool") found.add(scalar);
      if (n.nodeType !== "BinaryOperation" || !["==", "!=", "<", "<=", ">", ">="].includes(n.operator)) continue;
      for (const [left, right] of [[n.leftExpression, n.rightExpression], [n.rightExpression, n.leftExpression]]) {
        const slot = slotOf(left);
        if (slot && (literal(right) || parameterIds.has(right.referencedDeclaration))) found.add(slot);
      }
    }
    return [...found];
  }

  for (const method of methods.values()) {
    const { c, n } = method;
    const parameters = new Set(n.parameters.parameters.map((param) => param.id));
    for (const node of walk(n.body)) {
      const expression = guardExpression(node);
      const reads = guardSlots(expression, parameters);
      if (reads.length) method.guards.push({ expression, reads });
      const slot = slotOf(writeTarget(node));
      if (slot) method.writes.push({ slot, node });
      if (node.nodeType !== "FunctionCall") continue;
      const e = node.expression;
      // An arbitrary receiver has separate storage. Only follow local or statically qualified calls.
      if (e?.nodeType !== "Identifier" && !(e?.nodeType === "MemberAccess" &&
        (e.expression?.name === "super" || /^type\(contract /.test(e.expression?.typeDescriptions?.typeString || "")))) continue;
      const callee = methods.get(e.referencedDeclaration);
      if (callee && within(c, callee.c)) method.calls.push({ callee, site: node });
    }
    for (const invocation of n.modifiers || []) {
      const callee = methods.get(invocation.modifierName.referencedDeclaration);
      if (callee && within(c, callee.c)) method.calls.push({ callee, site: invocation });
    }
  }

  function closure(method) {
    const chain = new Set([method]);
    for (const member of chain) for (const call of member.calls) chain.add(call.callee);
    return chain;
  }

  return function evidence(site) {
    const anchor = [...methods.values()].find(({ c, n }) => c.name === site.contract &&
      n.name === site.fn && unit.lineAt(n) === site.line);
    if (!anchor) return null;

    const related = [...methods.values()].filter(({ c }) => within(anchor.c, c));
    const activity = closure(anchor);
    const written = new Set(related.flatMap(({ writes }) => writes.map(({ slot }) => slot)));
    const gates = [...activity].flatMap((m) => m.guards.map((gate) => ({ m, ...gate })))
      .filter(({ reads }) => reads.some((slot) => written.has(slot)));
    const phaseSlots = new Set(gates.flatMap(({ reads }) => reads.filter((slot) => written.has(slot))));
    if (!phaseSlots.size) return null;

    const declarations = new Map();
    function declaration(method) {
      const key = id(method.c, method.n);
      if (!declarations.has(key)) declarations.set(key, { id: key, ...location(method.c, method.n) });
      return key;
    }

    const entries = new Map();
    function entryRecord(method) {
      const key = declaration(method);
      if (!entries.has(key)) {
        entries.set(key, { id: key,
          reachable_declarations: [...closure(method)].filter((m) => m !== method)
            .map(declaration),
        });
      }
      return key;
    }
    entryRecord(anchor);
    const exposed = related.filter((m) => publicEntry(unit, m))
      .map((m) => ({ m, chain: closure(m) }));
    const slotEvidence = [...phaseSlots].map((slot) => {
      const reads = related.flatMap((m) => m.guards.filter((gate) => gate.reads.includes(slot))
        .map(({ expression }) => ({ id: id(m.c, expression), ...location(m.c, expression),
          declaration_id: declaration(m),
        })));
      const writes = related.flatMap((m) => m.writes.filter((write) => write.slot === slot)
        .map(({ node }) => ({ id: id(m.c, node), ...location(m.c, node),
          declaration_id: declaration(m),
          entry_ids: exposed.filter(({ chain }) => chain.has(m)).map(({ m: root }) => entryRecord(root)),
        })));
      return { id: id(slot.c, slot.n), ...location(slot.c, slot.n), reads, writes };
    });

    const phaseEvidence = gates.map(({ m, expression }) => ({
      id: id(m.c, expression),
      ...location(m.c, expression),
      call_sites: [...activity].flatMap((caller) => caller.calls.filter(({ callee }) => callee === m)
        .map(({ site: call }) => location(caller.c, call))),
    }));
    // Versions with different modifier arguments have different authorization windows.
    // A shared declaration alone is also insufficient to merge entry-specific predicates.
    const group = phaseEvidence.map((gate) => [gate.id, gate.call_sites.map(({ source }) => source)]);
    return {
      group, gates: phaseEvidence, slots: slotEvidence,
      entries: [...entries.values()], declarations: [...declarations.values()],
    };
  };
}

module.exports = { indexPhases };
