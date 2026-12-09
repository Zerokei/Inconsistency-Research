'use strict';

const { walk } = require('../73-smt-path-feasibility/ast.cjs');
const { parseSources } = require('../116-cross-contract-source-authorization/source-ast.cjs');

const ROUTINES = new Set(['FunctionDefinition', 'ModifierDefinition']);
const MAX_HELPERS = 5;
const key = (site) => JSON.stringify([site?.path, site?.start, site?.end]);
const type = (node) => node?.typeDescriptions?.typeString || '';
const builtinReference = (node) => node?.referencedDeclaration < 0 || node?.referencedDeclaration >= 2 ** 31;
const primitive = (node, name) => node?.nodeType === 'MemberAccess' &&
  node.memberName === name && node.expression?.name === 'msg' && builtinReference(node.expression);

function builtin(call, name) {
  const head = call?.expression;
  return call?.nodeType === 'FunctionCall' && head?.nodeType === 'Identifier' &&
    head.name === name && builtinReference(head);
}

function pureExpression(node) {
  if (!node) return true;
  switch (node.nodeType) {
    case 'Identifier':
    case 'Literal': return true;
    case 'MemberAccess': return pureExpression(node.expression);
    case 'IndexAccess': return pureExpression(node.baseExpression) && pureExpression(node.indexExpression);
    case 'IndexRangeAccess': return [node.baseExpression, node.startExpression, node.endExpression].every(pureExpression);
    case 'TupleExpression': return node.components.every(pureExpression);
    case 'Conditional': return [node.condition, node.trueExpression, node.falseExpression].every(pureExpression);
    case 'BinaryOperation': return pureExpression(node.leftExpression) && pureExpression(node.rightExpression);
    case 'UnaryOperation': return ['!', '-', '+', '~'].includes(node.operator) && pureExpression(node.subExpression);
    case 'FunctionCall': return node.kind === 'typeConversion' &&
      node.expression.nodeType === 'ElementaryTypeNameExpression' && node.arguments.every(pureExpression);
    default: return false;
  }
}

function checkCall(node) {
  return (builtin(node, 'require') || builtin(node, 'assert')) && node.arguments.length > 0 &&
    node.arguments.slice(1).every(pureExpression);
}

function onlyReverts(node) {
  if (node?.nodeType === 'Block' && node.statements.length === 1) return onlyReverts(node.statements[0]);
  return node?.nodeType === 'RevertStatement' || builtin(node?.expression, 'revert');
}

function effectFree(node, placeholder = false) {
  if (!node) return true;
  switch (node.nodeType) {
    case 'Block':
    case 'UncheckedBlock': return node.statements.every((statement) => effectFree(statement, placeholder));
    case 'PlaceholderStatement': return placeholder;
    case 'IfStatement': return pureExpression(node.condition) &&
      effectFree(node.trueBody, placeholder) && effectFree(node.falseBody, placeholder);
    case 'Return': return pureExpression(node.expression);
    case 'VariableDeclarationStatement': return pureExpression(node.initialValue);
    case 'ExpressionStatement': return pureExpression(node.expression) ||
      ((checkCall(node.expression) || builtin(node.expression, 'revert')) && node.expression.arguments.every(pureExpression));
    case 'RevertStatement': return (node.errorCall?.arguments || []).every(pureExpression);
    default: return false;
  }
}

function index(views) {
  const records = new Map();
  function record(view, node, owner) {
    const site = view.location(node);
    const entry = { view, node, owner, site };
    const id = key(site);
    records.set(id, records.has(id) ? null : entry);
    return entry;
  }
  for (const view of views) {
    if (view.mode !== 'typed') continue;
    for (const node of view.tree.nodes) {
      if (node.nodeType !== 'ContractDefinition') continue;
      const owner = record(view, node);
      owner.children = node.nodes
        .filter((child) => ROUTINES.has(child.nodeType) || child.nodeType === 'VariableDeclaration')
        .map((child) => record(view, child, owner));
    }
  }
  function resolve(view, node) {
    const site = view.references.get(node?.referencedDeclaration);
    return site && records.get(key(site));
  }
  return { at: (site) => records.get(key(site)), resolve };
}

function analysis(project, chain) {
  const gateCache = new Map();
  const writeCache = new Map();
  const methods = chain.flatMap(({ children }) => children.filter(({ node }) => ROUTINES.has(node.nodeType)));
  const state = chain.flatMap(({ children }) => children.filter(({ node }) => node.stateVariable));
  const stateSet = new Set(state);
  let routineContexts;

  function contexts() {
    routineContexts ??= methods.filter(({ node }) => node.body).map((method) => {
      const parents = new Map();
      const nodes = [...walk(method.node)];
      for (const node of nodes) for (const child of Object.values(node).flat())
        if (child?.nodeType) parents.set(child, node);
      return { method, nodes, parents };
    });
    return routineContexts;
  }

  function internal(method, head, kind) {
    if (!['Identifier', 'IdentifierPath'].includes(head?.nodeType)) return null;
    const found = project.resolve(method.view, head);
    if (!found?.node.body || found.node.nodeType !== kind || !chain.includes(found.owner)) return null;
    if (found.node.visibility === 'private') return found;
    const earlier = chain.slice(0, chain.indexOf(found.owner));
    // An inherited reference may use virtual dispatch. Overloads or overrides in
    // a more derived contract keep the call outside this proof.
    return earlier.some((owner) => owner.children.some(({ node }) =>
      node.nodeType === kind && node.name === found.node.name)) ? null : found;
  }

  function value(frame, node, remaining = MAX_HELPERS) {
    if (remaining < 1 || !node) return { frame, node };
    if (node.nodeType === 'Identifier' && frame.bindings.has(node.referencedDeclaration)) {
      const bound = frame.bindings.get(node.referencedDeclaration);
      return value(bound.frame, bound.node, remaining - 1);
    }
    if (node.nodeType !== 'FunctionCall') return { frame, node };
    if (node.kind === 'typeConversion' && /^address(?: payable)?$/.test(type(node)) &&
        node.expression.nodeType === 'ElementaryTypeNameExpression' && node.arguments.length === 1)
      return value(frame, node.arguments[0], remaining - 1);
    const call = invocation(frame, node, remaining - 1);
    const body = call?.method.node.body.statements;
    if (call?.method.node.modifiers.length === 0 && body?.length === 1 && body[0].nodeType === 'Return')
      return value(call, body[0].expression, remaining - 1);
    return { frame, node };
  }

  function bind(method, frame, args, remaining = MAX_HELPERS) {
    const parameters = method.node.parameters.parameters;
    if (parameters.length !== args.length || !args.every((arg) =>
      pureExpression(arg) || remaining > 0 && pureExpression(value(frame, arg, remaining).node))) return null;
    return { method, writerRole: frame.writerRole,
      bindings: new Map(parameters.map((parameter, i) => [parameter.id, { frame, node: args[i] }])) };
  }

  function invocation(frame, call, remaining) {
    if (call.kind !== 'functionCall' || call.names?.length) return null;
    const target = internal(frame.method, call.expression, 'FunctionDefinition');
    return target && bind(target, frame, call.arguments, remaining);
  }

  function stateField(frame, node) {
    const field = project.resolve(frame.method.view, node);
    return stateSet.has(field) ? field : null;
  }

  function accessRoot(node) {
    while (['IndexAccess', 'MemberAccess'].includes(node?.nodeType)) {
      if (node.nodeType === 'IndexAccess') node = node.baseExpression;
      else node = node.expression;
    }
    return node;
  }

  function roleField(frame, node) {
    let callerKeys = 0;
    while (['IndexAccess', 'MemberAccess'].includes(node?.nodeType)) {
      if (node.nodeType === 'MemberAccess') {
        if (!/^struct\b/.test(type(node.expression))) return null;
        node = node.expression;
        continue;
      }
      if (!/^mapping\b/.test(type(node.baseExpression))) return null;
      const index = value(frame, node.indexExpression);
      if (primitive(index.node, 'sender')) callerKeys++;
      else if (!(primitive(index.node, 'sig') || index.node?.nodeType === 'Literal' ||
          stateField(index.frame, index.node)?.node.constant ||
          (frame.writerRole && pureExpression(index.node) &&
            index.node?.nodeType === 'MemberAccess' &&
            stateField(index.frame, accessRoot(index.node)) === frame.writerRole))) return null;
      node = node.baseExpression;
    }
    return callerKeys === 1 && node?.nodeType === 'Identifier' ? stateField(frame, node) : null;
  }

  function predicate(frame, condition, expected) {
    const { frame: context, node } = value(frame, condition);
    if (!node) return null;
    if (node.nodeType === 'UnaryOperation' && node.operator === '!')
      return predicate(context, node.subExpression, !expected);
    if (node.nodeType === 'BinaryOperation') {
      if (node.operator === '&&' && expected && pureExpression(node) &&
          ![...walk(node)].some((child) => child.operator === '||' || child.nodeType === 'Conditional'))
        return predicate(context, node.leftExpression, true) || predicate(context, node.rightExpression, true);
      if (node.operator !== (expected ? '==' : '!=')) return null;
      const left = value(context, node.leftExpression), right = value(context, node.rightExpression);
      const authority = primitive(left.node, 'sender') ? right : primitive(right.node, 'sender') ? left : null;
      if (authority?.node?.nodeType !== 'Identifier') return null;
      const field = stateField(authority.frame, authority.node);
      if (field && /^(?:address\b|contract\b)/.test(type(field.node)))
        return { kind: 'identity', field, frame: context, node };
      return null;
    }
    if (expected && type(node) === 'bool') {
      const field = roleField(context, node);
      if (field) return { kind: 'role', field, frame: context, node };
    }
    return null;
  }

  const sourceEvidence = (method, node, kind) => ({ kind, ...method.view.location(node) });

  function prefix(frame, statements, depth) {
    for (const statement of statements) {
      const expression = statement.nodeType === 'ExpressionStatement' ? statement.expression : null;
      const rejection = statement.nodeType === 'IfStatement' && !statement.falseBody && onlyReverts(statement.trueBody);
      const condition = checkCall(expression) ? expression.arguments[0] : rejection ? statement.condition : null;
      if (condition) {
        const gate = predicate(frame, condition, !rejection);
        if (gate) return { ...gate, evidence: [
          sourceEvidence(frame.method, statement, 'receiver_guard'),
          sourceEvidence(gate.frame.method, gate.node, 'receiver_guard_predicate'),
        ] };
      }
      if (depth > 0 && expression?.nodeType === 'FunctionCall') {
        const called = invocation(frame, expression);
        const gate = called && routineGate(called, depth - 1);
        if (gate) return { ...gate, evidence: [sourceEvidence(frame.method, expression, 'receiver_guard_call'), ...gate.evidence] };
      }
      if (onlyReverts(statement) || !['ExpressionStatement', 'VariableDeclarationStatement'].includes(statement.nodeType) ||
          !effectFree(statement)) break;
    }
    return null;
  }

  function modifier(frame, call) {
    const target = internal(frame.method, call.modifierName, 'ModifierDefinition');
    if (!target) return null;
    const bound = bind(target, frame, call.arguments || []);
    const statements = target.node.body.statements;
    const placeholder = statements.findIndex(({ nodeType }) => nodeType === 'PlaceholderStatement');
    if (!bound || placeholder < 0 || [...walk(target.node.body)]
      .filter(({ nodeType }) => nodeType === 'PlaceholderStatement').length !== 1) return null;
    return { bound, statements, placeholder };
  }

  function routineGate(frame, depth, bodyPrefix) {
    if (!frame.method.node.body) return null;
    for (const call of frame.method.node.modifiers) {
      const applied = modifier(frame, call);
      if (!applied) return null;
      const gate = prefix(applied.bound, applied.statements.slice(0, applied.placeholder), depth);
      if (gate) return { ...gate, evidence: [sourceEvidence(frame.method, call, 'receiver_modifier_application'), ...gate.evidence] };
      if (!applied.statements.every((statement) => effectFree(statement, true))) return null;
    }
    return prefix(frame, bodyPrefix ?? frame.method.node.body.statements, depth);
  }

  const guard = (method) => {
    if (!gateCache.has(method)) gateCache.set(method, routineGate({ method, bindings: new Map() }, MAX_HELPERS));
    return gateCache.get(method);
  };

  function noEffect(method) {
    if (method.node.stateMutability === 'payable' || method.node.payable || !effectFree(method.node.body)) return false;
    const frame = { method, bindings: new Map() };
    return method.node.modifiers.every((call) =>
      modifier(frame, call)?.statements.every((statement) => effectFree(statement, true)));
  }

  function writes() {
    if (writeCache.size) return writeCache;
    for (const field of state) writeCache.set(field, { writes: [], escapes: [] });
    for (const { method, nodes, parents } of contexts()) {
      for (const node of nodes) {
        if (!['Identifier', 'MemberAccess'].includes(node.nodeType)) continue;
        const field = project.resolve(method.view, node);
        const facts = writeCache.get(field);
        if (!facts) continue;
        let place = node;
        let use = parents.get(place);
        while (use?.baseExpression === place || use?.expression === place && use.nodeType === 'MemberAccess' ||
            use?.nodeType === 'TupleExpression' && use.components.includes(place)) {
          place = use;
          use = parents.get(place);
        }
        if (use?.leftHandSide === place || use?.subExpression === place && ['delete', '++', '--'].includes(use.operator) ||
            use?.nodeType === 'FunctionCall' && use.expression === place && ['push', 'pop'].includes(place.memberName)) {
          facts.writes.push({ method, node: use });
        } else if (/^mapping\b|\bstorage\b/.test(type(place)) ||
            place.nodeType === 'TupleExpression' && /^mapping\b|\bstorage\b/.test(type(node))) {
          facts.escapes.push({ method, node: place });
        }
      }
    }
    return writeCache;
  }

  function constructorWrite({ method }) {
    return method.node.kind === 'constructor' || method.node.isConstructor;
  }

  let opaqueStorage;
  function hasOpaqueStorage() {
    opaqueStorage ??= methods.some(({ node }) => [...walk(node)].some((child) =>
      (child.nodeType === 'InlineAssembly' && (!child.AST || [...walk(child.AST)].some((assembly) =>
        assembly.nodeType === 'YulFunctionCall' && /^(?:sstore|delegatecall|callcode|verbatim_.*)$/.test(assembly.functionName.name)))) ||
      (child.nodeType === 'MemberAccess' &&
        ['delegatecall', 'callcode'].includes(child.memberName) && /^address\b/.test(type(child.expression)))));
    return opaqueStorage;
  }

  function authority(gate, visiting = new Set()) {
    const { field } = gate;
    if (visiting.has(field) || visiting.size >= MAX_HELPERS) return null;
    const declaration = sourceEvidence(field, field.node, 'receiver_authority_declaration');
    if (field.node.constant || field.node.mutability === 'immutable') return [declaration];
    if (hasOpaqueStorage()) return null;
    const facts = writes().get(field);
    if (facts.escapes.length) return null;
    const hasAnchor = Boolean(field.node.value) || facts.writes.some(constructorWrite);
    if (!hasAnchor && (!facts.writes.length || gate.kind === 'identity')) return null;
    const evidence = [declaration];
    for (const write of facts.writes) {
      evidence.push(sourceEvidence(write.method, write.node, 'receiver_authority_write'));
      if (constructorWrite(write)) continue;
      const writerGate = write.method.node.nodeType === 'FunctionDefinition' && guard(write.method);
      if (!writerGate) return null;
      const dependency = writerGate.field === field && hasAnchor ? [] :
        authority(writerGate, new Set([...visiting, field]));
      if (!dependency) return null;
      evidence.push(...writerGate.evidence, ...dependency);
    }
    return evidence;
  }

  let incoming;
  function callers() {
    if (incoming) return incoming;
    incoming = new Map(methods.map((method) => [method, []]));
    for (const context of contexts()) {
      for (const node of context.nodes) {
        if (!['Identifier', 'IdentifierPath', 'MemberAccess'].includes(node.nodeType)) continue;
        const target = project.resolve(context.method.view, node);
        if (!incoming.has(target)) continue;
        const parent = context.parents.get(node);
        const direct = parent?.nodeType === 'FunctionCall' && parent.expression === node &&
          internal(context.method, node, 'FunctionDefinition') === target;
        const applied = parent?.nodeType === 'ModifierInvocation' && parent.modifierName === node &&
          internal(context.method, node, 'ModifierDefinition') === target;
        incoming.get(target).push({ ...context, node: parent, resolved: direct || applied });
      }
    }
    return incoming;
  }

  function roleScope({ field }) {
    if (hasOpaqueStorage()) return null;
    const facts = writes().get(field);
    if (facts.escapes.length || !facts.writes.length) return null;
    const byMethod = new Map(contexts().map((context) => [context.method, context]));
    const evidence = [sourceEvidence(field, field.node, 'receiver_authority_declaration')];

    function guardedPath({ method, node, parents }, visited) {
      if (constructorWrite({ method })) return true;
      if (!parents || visited.has(method) || visited.size >= MAX_HELPERS) return false;
      const frame = { method, bindings: new Map(), writerRole: field };
      const accepted = (gate) => gate && (gate.kind === 'role' && gate.field === field || authority(gate));
      let child = node;
      for (let parent = parents.get(child); parent; parent = parents.get(child)) {
        const offset = parent.statements?.indexOf(child) ?? -1;
        if (offset >= 0) {
          const before = parent.statements.slice(0, offset);
          const gate = parent === method.node.body && method.node.nodeType === 'FunctionDefinition' ?
            routineGate(frame, MAX_HELPERS, before) : prefix(frame, before, MAX_HELPERS);
          if (accepted(gate)) {
            evidence.push(...gate.evidence);
            return true;
          }
        }
        child = parent;
      }
      if (['public', 'external'].includes(method.node.visibility)) return false;
      const nextVisited = new Set([...visited, method]);
      return callers().get(method).every((site) => site.resolved && guardedPath(site, nextVisited));
    }

    for (const { method, node } of facts.writes) {
      // Removing a boolean membership cannot grant entry to an unregistered actor.
      if (node.nodeType === 'Assignment' && node.operator === '=' && node.rightHandSide?.kind === 'bool' &&
          node.rightHandSide.value === 'false') continue;
      if (!guardedPath({ ...byMethod.get(method), node }, new Set())) return null;
      evidence.push(sourceEvidence(method, node, 'receiver_authority_write'));
    }
    return evidence;
  }

  return { authority, guard, noEffect, roleScope };
}

function makeFilter(sources, candidates) {
  const review = (reason, entry) => ({ lane: 'review', reason, evidence: entry ? [{ kind: 'receiver_entry', ...entry }] : [] });
  if (!candidates.length) return ({ entry }) => review('receiver_entry_unavailable', entry);
  const { views } = parseSources(sources);
  const project = index(views);
  const byReceiver = new Map();
  return (candidate) => {
    const { entry, receiverDeclaration } = candidate;
    if (candidate.coverage?.incomplete || candidate.coverage?.truncated)
      return review('receiver_source_incomplete', entry);
    const receiver = project.at(receiverDeclaration), method = project.at(entry);
    if (receiver?.node.nodeType !== 'ContractDefinition' || receiver.node.contractKind !== 'contract' ||
        method?.node.nodeType !== 'FunctionDefinition' || method.node.kind !== 'function' ||
        !['public', 'external'].includes(method.node.visibility) || !method.node.body ||
        !receiver.view.production(receiver.node) || !method.view.production(method.node))
      return review('receiver_typed_entry_unavailable', entry);
    const chain = receiver.node.linearizedBaseContracts?.map((referencedDeclaration) =>
      project.resolve(receiver.view, { referencedDeclaration }));
    if (!chain?.length || chain.some((base) => !base) || !chain.includes(method.owner))
      return review('receiver_inheritance_unresolved', entry);
    const moreDerived = chain.slice(0, chain.indexOf(method.owner));
    if (moreDerived.some((owner) => owner.children.some(({ node }) =>
      node.nodeType === 'FunctionDefinition' && node.name === method.node.name &&
      (!node.functionSelector || !method.node.functionSelector || node.functionSelector === method.node.functionSelector))))
      return review('receiver_entry_dispatch_unresolved', entry);

    if (!byReceiver.has(receiver)) byReceiver.set(receiver, analysis(project, chain));
    const verified = byReceiver.get(receiver);
    if (verified.noEffect(method)) return { lane: 'defer', reason: 'receiver_no_effect',
      evidence: [{ kind: 'receiver_body', ...method.view.location(method.node.body) }] };
    const gate = verified.guard(method);
    const authority = gate && verified.authority(gate);
    const scope = !authority && gate?.kind === 'role' ? verified.roleScope(gate) : null;
    if (!authority && !scope) return review('receiver_authorization_unconfirmed', entry);
    const evidence = [...new Map([...gate.evidence, ...(authority || scope)]
      .map((site) => [JSON.stringify([site.kind, key(site)]), site])).values()];
    const reason = scope ? 'receiver_role_scope_review' : gate.kind === 'identity' ?
      'receiver_configured_sender_gate' : 'receiver_trusted_role_gate';
    return { lane: 'defer', reason, evidence };
  };
}

module.exports = { makeFilter };
