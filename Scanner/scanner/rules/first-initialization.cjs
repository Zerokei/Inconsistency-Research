'use strict';

const {walk, span} = require('./73-ast.cjs');

const isRef = (node, id) => node?.nodeType === 'Identifier' && node.referencedDeclaration === id;
const literal = (node, value) => node?.nodeType === 'Literal' && node.value === value;
const not = node => node?.nodeType === 'UnaryOperation' && node.operator === '!' && node.subExpression;
const binary = (node, op) => node?.nodeType === 'BinaryOperation' && node.operator === op;
const assignment = stmt => stmt?.expression?.nodeType === 'Assignment' && stmt.expression;
const flagType = flag => flag?.stateVariable && flag.typeName?.name;

function requireCondition(stmt, ids) {
  const call = stmt?.expression, callee = call?.expression;
  if (stmt?.nodeType === 'ExpressionStatement' && call?.nodeType === 'FunctionCall' &&
      callee?.typeDescriptions?.typeIdentifier?.startsWith('t_function_require') && !ids.has(callee.referencedDeclaration) &&
      (call.arguments.length === 1 || call.arguments[1]?.nodeType === 'Literal'))
    return call.arguments[0];
}

// Prove the constructor exception from the resolved code-size helper, including across imports.
function constructorOnly(expr, ids) {
  if (expr?.nodeType !== 'FunctionCall' || expr.arguments.length) return false;
  const helper = ids.get(expr.expression.referencedDeclaration);
  if (helper?.visibility !== 'private' || helper.modifiers?.length || helper.body?.statements.length !== 1) return false;
  return noRuntimeCode(helper.body.statements[0].expression, ids);
}

function noRuntimeCode(expr, ids) {
  const call = not(expr), arg = call?.arguments?.[0];
  if (call?.nodeType !== 'FunctionCall' || call.arguments.length !== 1 || arg?.kind !== 'typeConversion' ||
      arg.typeDescriptions?.typeString !== 'address' || arg.arguments[0]?.name !== 'this' ||
      ids.has(arg.arguments[0].referencedDeclaration)) return false;
  const fn = ids.get(call.expression.referencedDeclaration);
  if (!fn || ids.get(fn.scope)?.contractKind !== 'library' || fn.visibility !== 'internal' ||
      fn.parameters.parameters.length !== 1 || fn.body?.statements.length !== 1 || fn.modifiers.length) return false;
  const test = fn.body.statements[0].expression;
  return fn.body.statements[0].nodeType === 'Return' && binary(test, '>') && literal(test.rightExpression,'0') &&
    test.leftExpression.memberName === 'length' && test.leftExpression.expression?.memberName === 'code' &&
    isRef(test.leftExpression.expression.expression, fn.parameters.parameters[0].id);
}

function rejectsConsumed(expr, flag, ids) {
  if (!expr) return false;
  if (expr.nodeType === 'TupleExpression' && !expr.isInlineArray && expr.components.length === 1)
    return rejectsConsumed(expr.components[0],flag,ids);
  if (binary(expr, '&&')) return rejectsConsumed(expr.leftExpression,flag,ids) || rejectsConsumed(expr.rightExpression,flag,ids);
  if (binary(expr, '||')) return rejectsConsumed(expr.leftExpression,flag,ids) && rejectsConsumed(expr.rightExpression,flag,ids);
  if (expr.nodeType === 'Conditional') return rejectsConsumed(expr.trueExpression,flag,ids) && rejectsConsumed(expr.falseExpression,flag,ids);
  if (noRuntimeCode(expr,ids) || constructorOnly(expr,ids)) return true;
  if (flagType(flag) === 'bool') return isRef(not(expr),flag.id);
  return binary(expr, '<') && isRef(expr.leftExpression,flag.id) && literal(expr.rightExpression,'1');
}

function localGuard(expr, ids) {
  // A callback while evaluating the guard would precede the lock itself.
  if (noRuntimeCode(expr,ids) || constructorOnly(expr,ids)) return true;
  if (expr.nodeType === 'FunctionCall') return false;
  if (expr.nodeType === 'Identifier' || expr.nodeType === 'Literal') return true;
  if (expr.nodeType === 'UnaryOperation') return expr.operator === '!' && localGuard(expr.subExpression,ids);
  if (expr.nodeType === 'BinaryOperation') return !expr.function && localGuard(expr.leftExpression,ids) && localGuard(expr.rightExpression,ids);
  if (expr.nodeType === 'Conditional') return [expr.condition,expr.trueExpression,expr.falseExpression].every(n => localGuard(n,ids));
  return expr.nodeType === 'TupleExpression' && expr.components.length === 1 && localGuard(expr.components[0],ids);
}

function consumes(write, ids) {
  if (!write || write.operator !== '=' || write.leftHandSide.nodeType !== 'Identifier') return;
  const flag = ids.get(write.leftHandSide.referencedDeclaration), type = flagType(flag);
  if ((type === 'bool' && literal(write.rightHandSide,'true')) ||
      (/^uint\d*$/.test(type) && literal(write.rightHandSide,'1'))) return flag;
}

function guardProof(body, ids) {
  const statements = body?.statements || [];
  // Only side-effect-free local boolean aliases may precede the guard or lock.
  const aliases = new Map();
  let guard, condition;
  for (const stmt of statements) {
    if (stmt.nodeType === 'VariableDeclarationStatement' && stmt.declarations.length === 1 &&
        not(stmt.initialValue)?.nodeType === 'Identifier') {
      aliases.set(stmt.declarations[0].id,not(stmt.initialValue).referencedDeclaration);
      continue;
    }
    if (!guard) {
      condition = requireCondition(stmt,ids);
      if (!condition || !localGuard(condition,ids)) return;
      guard = stmt;
      continue;
    }
    const flag = consumes(assignment(stmt), ids);
    if (flag && rejectsConsumed(condition,flag,ids)) return {flag, guard, commit:stmt};
    // Ordinary assignments can precede the lock without yielding execution.
    const write = assignment(stmt);
    if (write?.operator === '=' && write.leftHandSide.nodeType === 'Identifier' &&
        ['Identifier','Literal'].includes(write.rightHandSide.nodeType) &&
        ![...walk(condition)].some(n => isRef(n,write.leftHandSide.referencedDeclaration)) &&
        !aliases.has(write.leftHandSide.referencedDeclaration)) continue;
    // Boolean OZ guards accept a nested call only while constructing the contract.
    // At runtime a successful call therefore takes the top-level branch.
    if (stmt.nodeType === 'IfStatement' && !stmt.falseBody && condition.nodeType === 'Conditional' &&
        condition.condition.nodeType === 'Identifier' && constructorOnly(condition.trueExpression,ids) &&
        isRef(condition.condition, aliases.get(stmt.condition?.referencedDeclaration))) {
      const writes = stmt.trueBody.statements || [];
      for (const step of writes) {
        const locked = consumes(assignment(step),ids);
        if (!locked) break;
        if (rejectsConsumed(condition.falseExpression,locked,ids)) return {flag:locked, guard, commit:step};
      }
    }
    return;
  }
}

function preservesFlag(write, flag, previous, ids) {
  if (write.operator !== '=' || !isRef(write.leftHandSide,flag.id)) return false;
  const value = write.rightHandSide;
  if (flagType(flag) === 'bool') return literal(value,'true');
  if (value.nodeType === 'Literal') return /^\d+$/.test(value.value) && BigInt(value.value) > 0n;
  if (value.memberName === 'max' && value.expression?.expression?.name === 'type' &&
      value.expression.arguments?.[0]?.typeName?.name === flagType(flag)) return true;
  // A versioned reinitializer may only increase the version under this dominating require.
  const cond = requireCondition(previous, ids);
  const comparison = binary(cond,'&&') ? cond.rightExpression : cond;
  return binary(comparison,'<') && isRef(comparison.leftExpression,flag.id) &&
    value.nodeType === 'Identifier' && isRef(comparison.rightExpression,value.referencedDeclaration);
}

function preservesStorage(chain, flag, ids, unitFor) {
  const queue = chain.flatMap(c => c.nodes);
  const visited = new Set();
  for (const def of queue) {
    if (!def || visited.has(def.id)) continue;
    visited.add(def.id);
    for (const n of walk(def)) {
      if (n.nodeType === 'InlineAssembly') {
        const [start,end] = span(n);
        if (/\b(sstore|delegatecall|callcode|selfdestruct|suicide)\b|(?:\.slot|_slot)\s*:=/i.test(unitFor(n).raw.toString('utf8',start,end))) return false;
      }
      if (n.nodeType === 'FunctionCall') {
        const expr = n.expression.nodeType === 'FunctionCallOptions' ? n.expression.expression : n.expression;
        if (['delegatecall','callcode','selfdestruct','suicide'].includes(expr.memberName || expr.name)) return false;
        const target = ids.get(expr.referencedDeclaration);
        if (target?.kind === 'freeFunction' || ids.get(target?.scope)?.contractKind === 'library') queue.push(target);
        if (target?.typeName?.nodeType === 'FunctionTypeName' && target.typeName.visibility === 'internal') return false;
      }
      if (n.nodeType === 'UnaryOperation' && ['delete','++','--'].includes(n.operator) && isRef(n.subExpression,flag.id)) return false;
      if (n.nodeType !== 'Assignment' || ![...walk(n.leftHandSide)].some(x => isRef(x,flag.id))) continue;
      // Only a write that actually needs the version comparison may use this exception.
      if (preservesFlag(n,flag,null,ids)) continue;
      const guarded = [...walk(def)].some(block => block.statements?.some((s,i,stmts) =>
        assignment(s) === n && preservesFlag(n,flag,stmts[i-1],ids)));
      if (!guarded) return false;
    }
  }
  return true;
}

function firstInitialization(fn, chain, ids, unitFor) {
  if (unitFor(fn).mode !== 'typed') return;
  const firstModifier = ids.get(fn.modifiers[0]?.modifierName.referencedDeclaration);
  const setupName = /^_*(?:init|initialize|initialise)$|^__\w+_init_*$/;
  // A one-shot business operation may have its own flag. Only extend the
  // startup scope to aliases that share the actual startup modifier declaration.
  if (!setupName.test(fn.name) && !(firstModifier && chain.some(c => c.nodes.some(n =>
    n.nodeType === 'FunctionDefinition' && setupName.test(n.name) && ['external','public'].includes(n.visibility) &&
    n.modifiers[0]?.modifierName.referencedDeclaration === firstModifier.id)))) return;
  if (chain.some(c => c.nodes.some(n => (n.kind === 'fallback' || n.isFallback) &&
      !(n.modifiers?.length === 0 && n.body?.statements.every(s => s.nodeType === 'RevertStatement'))))) return;
  // An outer modifier can have an independent write or skip the guarded body.
  const source = fn.modifiers.length ? firstModifier : fn;
  if (!source || (source !== fn && (source.nodeType !== 'ModifierDefinition' || source.virtual || source.parameters.parameters.length))) return;
  const proof = guardProof(source.body,ids);
  if (!proof || !preservesStorage(chain,proof.flag,ids,unitFor)) return;
  const location = n => {
    const u = unitFor(n);
    return {path:u.path, line:u.lineAt(n), sha256:u.sha};
  };
  return {field:proof.flag.name, declaration:location(proof.flag), guard:location(proof.guard), commit:location(proof.commit),
    reason:'业务地址写入受同一实例的首次初始化守卫约束，正常初始化后该入口无法再执行写入。'};
}

module.exports = {firstInitialization};
