'use strict';

const {walk, callable, span} = require('../73-smt-path-feasibility/ast.cjs');

const is = (node, kind) => node?.nodeType === kind;
const type = node => node?.typeDescriptions?.typeIdentifier || '';
const builtin = (node, name) => is(node, 'Identifier') &&
  node.name === name && type(node).startsWith('t_function_' + name + '_');
const message = (node, field) => is(node, 'MemberAccess') && node.memberName === field &&
  type(node.expression) === 't_magic_message';
const ref = (node, ctx) => is(node, 'Identifier') && ctx.byId.get(node.referencedDeclaration);
const sameRef = (a, b) => is(a, 'Identifier') && is(b, 'Identifier') &&
  a.referencedDeclaration >= 0 && a.referencedDeclaration === b.referencedDeclaration;

function entryPrefix(node) {
  if (message(node, 'data') || message(node, 'sig')) return true;
  if (!is(node, 'FunctionCall')) return false;
  const kind = type(node.expression);
  return (kind.startsWith('t_function_bytesconcat_') || kind.startsWith('t_function_abiencodepacked_')) &&
    entryPrefix(node.arguments[0]);
}

function fixedPrincipal(node, ctx) {
  const converted = is(node, 'FunctionCall') && node.kind === 'typeConversion' &&
    type(node).startsWith('t_address') && node.arguments.length === 1;
  const declaration = ref(converted ? node.arguments[0] : node, ctx);
  return declaration?.stateVariable && ['immutable', 'constant'].includes(declaration.mutability) &&
    /^(t_address|t_contract)/.test(type(declaration));
}

function requireCondition(statement) {
  const call = statement?.expression;
  return is(statement, 'ExpressionStatement') && is(call, 'FunctionCall') &&
    builtin(call.expression, 'require') &&
    call.arguments.slice(1).every(arg => is(arg, 'Literal')) ? call.arguments[0] : null;
}

function equality(node, predicate) {
  return is(node, 'BinaryOperation') && node.operator === '==' &&
    (predicate(node.leftExpression, node.rightExpression) || predicate(node.rightExpression, node.leftExpression));
}

function callerGate(node, ctx) {
  return equality(node, (left, right) => message(left, 'sender') && fixedPrincipal(right, ctx));
}

function rejectsOtherCaller(stmt, ctx) {
  if (!is(stmt, 'IfStatement') || stmt.falseBody) return false;
  const test = stmt.condition;
  if (!is(test, 'BinaryOperation') || test.operator !== '!=') return false;
  const {leftExpression: left, rightExpression: right} = test;
  const restricted = (message(left, 'sender') && fixedPrincipal(right, ctx)) ||
    (message(right, 'sender') && fixedPrincipal(left, ctx));
  const body = stmt.trueBody;
  const reject = is(body, 'Block') && body.statements.length === 1 ? body.statements[0] : body;
  return restricted && (is(reject, 'RevertStatement') ||
    (is(reject, 'ExpressionStatement') && builtin(reject.expression?.expression, 'revert')));
}

// Match keccak256(abi.encode(target, data)) with compiler-bound identifiers.
// Encoding and both operands must be exactly the ones used by this CALL.
function commitsCall(node, site) {
  if (!is(node, 'FunctionCall') || !builtin(node.expression, 'keccak256')) return false;
  const encoded = node.arguments[0];
  return is(encoded, 'FunctionCall') && type(encoded.expression).startsWith('t_function_abiencode_') &&
    encoded.arguments.length === 2 && sameRef(encoded.arguments[0], callable(site).expression) &&
    sameRef(encoded.arguments[1], site.arguments[0]);
}

function nonzero(node, principal) {
  if (!is(node, 'BinaryOperation') || node.operator !== '!=') return false;
  const zero = expr => is(expr, 'FunctionCall') && expr.kind === 'typeConversion' &&
    type(expr).startsWith('t_address') && expr.arguments.length === 1 &&
    is(expr.arguments[0], 'Literal') && expr.arguments[0].value === '0';
  return (sameRef(node.leftExpression, principal) && zero(node.rightExpression)) ||
    (sameRef(node.rightExpression, principal) && zero(node.leftExpression));
}

function signedCall(condition, previous, site, ctx) {
  return equality(condition, (recover, signer) => fixedPrincipal(signer, ctx) &&
    previous.some(test => nonzero(test, signer)) && is(recover, 'FunctionCall') &&
    builtin(recover.expression, 'ecrecover') && recover.arguments.slice(1).every(arg => is(arg, 'Identifier')) &&
    commitsCall(recover.arguments[0], site));
}

// A private mapping of approved instructions in a closed contract. Reject complex
// writes, storage aliases, inheritance, library calls and assembly conservatively.
function protectedQueue(index, site, ctx, owner) {
  if (!is(index, 'IndexAccess') || !commitsCall(index.indexExpression, site)) return false;
  const queue = ref(index.baseExpression, ctx);
  if (!queue?.stateVariable || queue.visibility !== 'private' || owner.baseContracts.length ||
      !owner.nodes.includes(queue) || type(queue) !== 't_mapping$_t_bytes32_$_t_bool_$') return false;
  // A derived contract can also introduce arbitrary storage writes.
  if ([...ctx.byId.values()].some(n => is(n, 'ContractDefinition') && n.id !== owner.id &&
      n.linearizedBaseContracts?.includes(owner.id))) return false;
  let wrote = false;
  for (const fn of owner.nodes.filter(n => n.body)) {
    const nodes = [...walk(fn.body)];
    if (nodes.some(n => is(n, 'InlineAssembly') || ['delegatecall', 'callcode'].includes(n.memberName) ||
        (is(n, 'FunctionCall') && ctx.byId.has(callable(n).referencedDeclaration)))) return false;
    const uses = nodes.filter(n => is(n, 'Identifier') && n.referencedDeclaration === queue.id);
    const seen = new Set();
    for (const stmt of fn.body.statements) {
      const assign = stmt.expression;
      const lhs = assign?.leftHandSide;
      if (!is(assign, 'Assignment') || assign.operator !== '=' || !is(lhs, 'IndexAccess') ||
          ref(lhs.baseExpression, ctx)?.id !== queue.id || !is(assign.rightHandSide, 'Literal')) continue;
      if (assign.rightHandSide.value === 'true') {
        if (fn.kind !== 'constructor' && (fn.modifiers.length ||
            !fn.body.statements.slice(0, fn.body.statements.indexOf(stmt)).some(s => callerGate(requireCondition(s), ctx)))) return false;
        wrote = true;
      }
      seen.add(lhs.baseExpression.id);
    }
    // Only allow direct require(queue[key]) reads besides the enumerated writes.
    for (const stmt of fn.body.statements) {
      const test = requireCondition(stmt);
      if (is(test, 'IndexAccess') && ref(test.baseExpression, ctx)?.id === queue.id) seen.add(test.baseExpression.id);
    }
    if (uses.some(use => !seen.has(use.id))) return false;
  }
  return wrote;
}

function assess(spots) {
  const {func, site, ctx, owner} = spots[0];
  const keep = {decision: 'review', reason: 'selector_authority_unresolved'};
  if (!['external', 'public'].includes(func.visibility) || func.kind !== 'function') return keep;
  const direct = spots.length === 1;
  if (direct && func.name && entryPrefix(site.arguments[0])) {
    return {decision: 'exclude', reason: 'fixed_entry_selector'};
  }
  const checked = [];
  const statements = func.body.statements;
  const only = statements.length === 1 && statements[0];
  if (direct && !func.modifiers.length && only && [only.expression, only.initialValue].includes(site) &&
      is(site.expression, 'MemberAccess') && site.arguments.length === 1 &&
      func.parameters.parameters.includes(ref(site.arguments[0], ctx)) &&
      type(site.arguments[0]).startsWith('t_bytes_') &&
      (func.parameters.parameters.includes(ref(site.expression.expression, ctx)) ||
       fixedPrincipal(site.expression.expression, ctx))) {
    return {decision: 'review', reason: 'caller_selects_function'};
  }
  for (const [i, stmt] of statements.entries()) {
    if (span(stmt)[0] > span(site)[0]) break;
    if (rejectsOtherCaller(stmt, ctx)) return {decision: 'exclude', reason: 'fixed_caller_role'};
    const test = requireCondition(stmt);
    if (callerGate(test, ctx)) return {decision: 'exclude', reason: 'fixed_caller_role'};
    if (span(stmt)[1] > span(site)[0]) break;
    const next = statements[i + 1];
    const simpleCall = next && [next.expression, next.initialValue].includes(site) &&
      is(site.expression, 'MemberAccess') && site.arguments.length === 1 &&
      [site.expression.expression, site.arguments[0]].every(arg =>
        func.parameters.parameters.includes(ref(arg, ctx)));
    if (direct && test && simpleCall && !func.modifiers.length) {
      if (signedCall(test, checked, site, ctx)) return {decision: 'exclude', reason: 'signed_instruction'};
      if (protectedQueue(test, site, ctx, owner)) return {decision: 'exclude', reason: 'queued_instruction'};
    }
    // Later assignments or side effects could change an authenticated operand.
    // Consequently an approval is usable only in a straight prefix of requires.
    if (!test) break;
    checked.push(test);
  }
  return keep;
}

module.exports = {assess};
