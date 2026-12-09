'use strict';

const {walk} = require('../73-smt-path-feasibility/ast.cjs');

const type = n => n?.typeDescriptions?.typeString || '';
const address = n => /^(address( payable)?|contract [\w$.]+)$/.test(type(n));
const builtin = (n, name) => n?.nodeType === 'YulFunctionCall' && n.functionName.name === name;
const bindings = block => new Map((Array.isArray(block.externalReferences) ? block.externalReferences : [])
  .filter(ref => Number.isInteger(ref.declaration) && !ref.isSlot && !ref.isOffset && !ref.suffix)
  .map(ref => [ref.src, ref.declaration]));

function yulAssignments(body) {
  const assigned = new Set();
  for (const block of walk(body)) {
    if (block.nodeType !== 'InlineAssembly') continue;
    const refs = bindings(block);
    for (const node of walk(block.AST)) {
      if (node.nodeType !== 'YulAssignment') continue;
      for (const lhs of node.variableNames) {
        if (refs.has(lhs.src)) assigned.add(refs.get(lhs.src));
      }
    }
  }
  return assigned;
}

// Use the compiler's declaration at this byte span; identifiers in Yul have
// their own scope. Only exact, numeric storage keys participate in a join.
function fixedSlot(method, argument, refs) {
  let declaration = {c:method.c, n:argument};
  let literal = argument;
  if (argument.nodeType === 'YulIdentifier') {
    const id = refs.get(argument.src);
    declaration = method.c.line.map(c => c.decl.get(argument.name)).find(d => d && d.n.id === id);
    if (!declaration?.n.constant || !['bytes32', 'uint256'].includes(type(declaration.n))) return null;
    literal = declaration.n.value;
  }
  if (!['YulLiteral', 'Literal'].includes(literal?.nodeType) || literal.kind !== 'number'
      || typeof literal.value !== 'string') return null;
  const raw = literal.value.replace(/_/g, '');
  if (!/^(?:0x[0-9a-f]+|[0-9]+)$/i.test(raw)) return null;
  const hex = BigInt(raw).toString(16);
  if (hex.length > 64) return null;
  const slot = '0x' + hex.padStart(64, '0');
  return {slot, shape:'fixed_slot:' + slot, label:argument.name || slot, keys:[], declaration};
}

const methodFacts = new WeakMap();
function inputs(method) {
  if (methodFacts.has(method)) return methodFacts.get(method);
  const written = yulAssignments(method.n.body);
  const origins = new Map(method.params.map((p, index) => [p.id, {decl:p, origin:'p' + index}]));
  for (const n of walk(method.n.body)) {
    const lhs = n.nodeType === 'Assignment' ? n.leftHandSide
      : n.nodeType === 'UnaryOperation' && ['delete', '++', '--'].includes(n.operator) && n.subExpression;
    if (lhs) for (const target of walk(lhs)) written.add(target.referencedDeclaration);
  }
  // A decoded address depends on the bytes argument. Its value is not equal
  // to the argument or its sibling components; never reuse this as a guard fact.
  for (const n of walk(method.n.body)) {
    if (n.nodeType !== 'VariableDeclarationStatement') continue;
    const rhs = n.initialValue;
    if (rhs?.nodeType === 'Identifier' && n.declarations.length === 1) {
      const decl = n.declarations[0];
      const from = origins.get(rhs.referencedDeclaration);
      if (from && !written.has(from.decl.id) && (address(decl) || decl?.typeName?.name === 'bytes'))
        origins.set(decl.id, {...from, decl});
      continue;
    }
    if (rhs?.nodeType !== 'FunctionCall' ||
        !rhs.expression.typeDescriptions?.typeIdentifier?.startsWith('t_function_abidecode_')) continue;
    const payload = rhs.arguments[0];
    const input = origins.get(payload.referencedDeclaration);
    if (payload.nodeType !== 'Identifier' || input?.decl.typeName?.name !== 'bytes' || written.has(input.decl.id)) continue;
    for (const [index, component] of n.declarations.entries()) {
      if (address(component)) origins.set(component.id, {decl:component, origin:input.origin,
        decode:{decodeLine:method.u.lineAt(rhs), decodeComponent:index + 1}});
    }
  }
  for (const [id, source] of origins) {
    if (written.has(id) || !address(source.decl)) origins.delete(id);
  }
  methodFacts.set(method, origins);
  return origins;
}

function assemblyWrites(method, block) {
  const statements = block.AST?.statements;
  if (!statements?.length || !statements.every(s => s.nodeType === 'YulExpressionStatement'
      && builtin(s.expression, 'sstore'))) return [];
  const refs = bindings(block);
  const last = new Map();
  for (const {expression} of statements) {
    const [key, value] = expression.arguments;
    const path = fixedSlot(method, key, refs);
    if (!path) {
      last.clear(); // An unknown key may overwrite any earlier store in this block.
      continue;
    }
    last.delete(path.slot);
    if (value.nodeType !== 'YulIdentifier') continue;
    const input = inputs(method).get(refs.get(value.src));
    if (input) last.set(path.slot, {node:expression, path, origins:[input.origin],
      form:'fixed_slot', decode:input.decode});
  }
  return [...last.values()];
}

function getterPath(caller, node, ctx) {
  while (node?.kind === 'typeConversion' && node.arguments.length === 1) node = node.arguments[0];
  if (node?.nodeType !== 'FunctionCall' || node.arguments.length || node.expression.nodeType !== 'Identifier') return null;
  const method = ctx.resolveLocalMethod(caller, node.expression, 0);
  if (!method || method.n.id !== node.expression.referencedDeclaration || !caller.c.line.includes(method.c)
      || method.n.virtual || method.n.modifiers?.length) return null;
  const returns = method.n.returnParameters.parameters;
  const statements = method.n.body?.statements || [];
  if (returns.length !== 1 || !address(returns[0]) || statements.length !== 1) return null;
  const block = statements[0];
  if (block.nodeType !== 'InlineAssembly' || block.AST?.statements?.length !== 1) return null;
  const load = block.AST.statements[0];
  if (load.nodeType !== 'YulAssignment' || load.variableNames.length !== 1 || !builtin(load.value, 'sload')) return null;
  const refs = bindings(block);
  if (refs.get(load.variableNames[0].src) !== returns[0].id) return null;
  const path = fixedSlot(method, load.value.arguments[0], refs);
  return path && {...path, read:{getter:method.name, source:method.u.sha, line:method.u.lineAt(load.value)}};
}

module.exports = {assemblyWrites, getterPath, yulAssignments};
