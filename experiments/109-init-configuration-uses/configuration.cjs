"use strict";
const {walk, span} = require("../73-smt-path-feasibility/ast.cjs");
function indexConfiguration(methods, state, loc) {
  const bySlot = new Map();
  function visit(m, n, parents) {
    if (!n?.nodeType) return;
    const slot = state(m,n);
    if (slot) {
      const chain = [...parents].reverse();
      const contexts = chain.slice(0,chain.findIndex(p => p.nodeType === "Block") + 1);
      const assignment = contexts.find(p => p.nodeType === "Assignment");
      const decision = contexts.find(p => (p.nodeType === "FunctionCall" &&
        ["require","assert"].includes(p.expression?.name)) ||
        (p.nodeType === "IfStatement" && (p.condition === n || contexts.includes(p.condition))));
      const statement = contexts.find(p => ["Return","VariableDeclarationStatement","ExpressionStatement","EmitStatement"].includes(p.nodeType));
      const snippet = decision?.condition || decision || statement;
      if (snippet && !(assignment?.leftHandSide === n && assignment.operator === "=")) {
        const receiver = contexts.some(p => p.nodeType === "FunctionCall" &&
          p.expression?.nodeType === "MemberAccess" &&
          (p.expression.expression === n || contexts.includes(p.expression.expression)));
        const arithmetic = contexts.some(p => p.nodeType === "BinaryOperation" &&
          ["+","-","*","/","%","**"].includes(p.operator));
        const role = receiver ? (decision?.nodeType === "FunctionCall" ? "call_in_guard" :
          decision ? "call_in_branch" : "call_receiver") :
          arithmetic ? "arithmetic" : decision ? "condition" : "other_read";
        if (!bySlot.has(slot)) bySlot.set(slot,new Map());
        const roles = bySlot.get(slot);
        if (!roles.has(role)) roles.set(role,new Map());
        roles.get(role).set(snippet.id,{m,snippet});
      }
    }
    for (const value of Object.values(n))
      for (const child of Array.isArray(value) ? value : [value])
        if (child?.nodeType) visit(m,child,[...parents,n]);
  }
  for (const m of methods) visit(m,m.n.body,[]);
  function valueSource(m,rhs) {
    if (rhs.nodeType === "Literal") return "literal";
    if (rhs.nodeType === "Identifier") {
      if (m.n.parameters.parameters.some(p => m.u.typed ?
        rhs.referencedDeclaration === p.id : p.name === rhs.name)) return "function_parameter";
      if (state(m,rhs)) return "state_reference";
    }
    if (rhs.memberName === "sender" && rhs.expression?.name === "msg") return "caller";
    return "expression";
  }
  return function describe(entry, reachable) {
    const writes = new Map();
    for (const m of reachable) for (const n of walk(m.n.body)) {
      if (n.nodeType !== "Assignment") continue;
      let lhs = n.leftHandSide;
      while (["IndexAccess","MemberAccess"].includes(lhs.nodeType)) lhs = lhs.baseExpression || lhs.expression;
      const slot = state(m,lhs);
      if (!slot) continue;
      if (!writes.has(slot)) writes.set(slot,[]);
      writes.get(slot).push({...loc(m,n), assignment:m.u.text(n), rhs_kind:valueSource(m,n.rightHandSide)});
    }
    const bases = entry.c.linearizedBaseContracts || [entry.c.id];
    return [...writes].map(([slot,assignments]) => {
      const uses = [];
      for (const [role,examples] of bySlot.get(slot) || []) {
        const eligible = [...examples.values()].filter(({m}) => !reachable.has(m) && bases.includes(m.c.id));
        eligible.sort((a,b) => span(a.snippet)[1]-span(a.snippet)[0]-(span(b.snippet)[1]-span(b.snippet)[0]));
        if (eligible.length) {
          const {m,snippet} = eligible[0];
          uses.push({role,count:eligible.length,...loc(m,snippet),source:m.u.text(snippet)});
        }
      }
      return {declaration:loc(slot), assignments, uses};
    });
  };
}
module.exports = {indexConfiguration};
