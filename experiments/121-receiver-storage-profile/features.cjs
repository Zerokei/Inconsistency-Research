'use strict';

const { callable, nodes, walk } = require('../73-smt-path-feasibility/ast.cjs');

const ROUTINES = new Set(['FunctionDefinition', 'ModifierDefinition']);
const MUTATIONS = new Set(['delete', '++', '--']);
const SYNTAX_BUILTINS = new Set([
  'abi', 'addmod', 'assert', 'blockhash', 'ecrecover', 'gasleft', 'keccak256', 'mulmod',
  'require', 'revert', 'ripemd160', 'selfdestruct', 'sha256', 'suicide', 'type',
]);
const EXTERNAL_CALL = /^t_function_(?:external|barecall|barecallcode|baredelegatecall|barestaticcall|send|transfer|delegatecall)_/;
const COUNTS = [
  'StorageWrites', 'DistinctStorageRoots', 'ParameterKeyWrites', 'ParameterAddressKeyWrites', 'SenderKeyWrites', 'SelfKeyWrites',
  'OtherKeyWrites', 'UnknownKeyWrites', 'ParameterKeyAssignments', 'ParameterKeyDeletes',
  'ParameterKeyIncrements', 'ParameterKeyDecrements', 'ParameterAddressKeyDecrements', 'ParameterAddressKeyZeroAssignments',
  'ScalarAssignments', 'ParameterValueScalarAssignments',
  'Appends', 'ZeroAssignments', 'Deletes', 'Increments', 'Decrements', 'ExternalCalls', 'ContractCreations',
];
const STATUS = [
  'entryUnavailable', 'syntaxLimited', 'inheritanceUnresolved', 'helperUnresolved',
  'storageUnresolved', 'externalCallUnresolved',
];
const MAX_DEPTH = 8;
const MAX_CONTEXTS = 128;
const UNKNOWN_TARGET = Symbol('unknown storage target');
const UNKNOWN_VALUE = { kind: 'unknown' };
const OTHER_VALUE = { kind: 'other' };

const key = ({ path, start }) => JSON.stringify([path, start]);
const reference = (node) => node?.referencedDeclaration ?? node?.pathNode?.referencedDeclaration;
const typeId = (node) => node?.typeDescriptions?.typeIdentifier || '';
const writtenName = (node) => node?.name || node?.namePath || node?.pathNode?.name;
const address = (type) => /^(?:address|address payable)$/.test(type || '');
const params = (node) => node.parameters?.parameters || [];
const scalar = (node) => /^t_(?:address|bool|int\d+|uint\d+|fixed|ufixed|bytes\d+|enum|contract|userDefinedValueType)(?:$|[_$\d])/.test(typeId(node));
const builtin = (node, name) => node?.nodeType === 'Identifier' && node.name === name &&
  (reference(node) === undefined || reference(node) < 0 || reference(node) >= 2 ** 31);

function index(views) {
  const locations = new Map(), contracts = new Map();
  function record(view, node, owner) {
    const site = view.location(node);
    const entry = { view, node, owner, site };
    const id = key(site);
    locations.set(id, locations.has(id) ? null : entry);
    return entry;
  }
  for (const view of views) {
    const local = [];
    contracts.set(view, local);
    for (const node of view.tree.nodes) {
      if (node.nodeType === 'FunctionDefinition') record(view, node);
      if (node.nodeType !== 'ContractDefinition') continue;
      const owner = record(view, node);
      local.push(owner);
      owner.children = node.nodes.filter((child) => ROUTINES.has(child.nodeType) || child.nodeType === 'VariableDeclaration')
        .map((child) => record(view, child, owner));
    }
  }
  const at = (site) => {
    const found = site && locations.get(key(site));
    return found && (site.end == null || site.end === found.site.end) ? found : null;
  };
  const resolve = (view, node) => at(view.references.get(reference(node)));
  function lineage(receiver) {
    if (receiver.view.mode === 'typed') {
      const chain = (receiver.node.linearizedBaseContracts || []).map((id) =>
        resolve(receiver.view, { referencedDeclaration: id }));
      return { chain: chain.filter(Boolean), incomplete: !chain.length || chain.some((owner) => !owner) };
    }
    const chain = [];
    let incomplete = false;
    function visit(owner) {
      if (chain.includes(owner)) return;
      chain.push(owner);
      for (const { baseName } of owner.node.baseContracts || []) {
        const matches = contracts.get(owner.view).filter(({ node }) => node.name === writtenName(baseName));
        if (matches.length === 1) visit(matches[0]);
        else incomplete = true;
      }
    }
    visit(receiver);
    return { chain, incomplete };
  }
  return { at, resolve, lineage };
}

function* places(node) {
  if (node?.nodeType === 'TupleExpression') {
    for (const part of node.components) yield* places(part);
  } else if (node) yield node;
}

function* assignments(left, right) {
  if (!left) return;
  if (left.nodeType !== 'TupleExpression') {
    yield [left, right];
    return;
  }
  if (left.components.length === 1) {
    const value = right?.nodeType === 'TupleExpression' ? sourceArgument(right) : right;
    yield* assignments(left.components[0], value || right);
    return;
  }
  const values = right?.nodeType === 'TupleExpression' ? right.components : [];
  for (const [i, place] of left.components.entries()) yield* assignments(place, values[i]);
}

function routine(method) {
  if (method.routine) return method.routine;
  const byId = new Map(), byName = new Map(), initializers = new Map(), mutations = new Set(), parents = new Map();
  const all = [...walk(method.node)];
  for (const node of all) {
    for (const child of nodes(node)) parents.set(child, node);
    if (node.nodeType === 'VariableDeclaration') {
      byId.set(node.id, node);
      if (node.name) byName.set(node.name, byName.has(node.name) ? null : node);
    }
    if (node.nodeType === 'VariableDeclarationStatement' && node.declarations.length === 1)
      initializers.set(node.declarations[0], node.initialValue);
  }
  const local = (node) => method.view.mode === 'typed' ? byId.get(reference(node)) : byName.get(writtenName(node));
  for (const node of all) {
    const written = node.nodeType === 'Assignment' ? node.leftHandSide :
      node.nodeType === 'UnaryOperation' && MUTATIONS.has(node.operator) ? node.subExpression : null;
    for (const place of places(written)) {
      if (place.nodeType === 'Identifier') mutations.add(local(place));
    }
  }
  return method.routine = { byName, initializers, mutations, parents, local };
}

function elementary(node) {
  return writtenName(node?.typeName) || (typeof node?.typeName === 'string' ? node.typeName : null);
}

function sourceArgument(node) {
  if (node?.nodeType === 'TupleExpression' && node.components.length === 1 && !node.isInlineArray)
    return node.components[0];
  if (node?.nodeType !== 'FunctionCall' || node.arguments.length !== 1) return null;
  const head = callable(node);
  return node.kind === 'typeConversion' || head.nodeType === 'ElementaryTypeNameExpression' ? node.arguments[0] : null;
}

function origin(frame, node, depth = 0) {
  if (!node || depth > MAX_DEPTH) return UNKNOWN_VALUE;
  const { method, bindings } = frame;
  const context = routine(method);
  const syntax = method.view.mode === 'syntax';
  if (node.nodeType === 'Literal') {
    const zero = node.value === 'false' || node.kind === 'number' && /^(?:0+|0x0+)$/i.test(node.value);
    return { kind: 'other', zero };
  }
  const converted = sourceArgument(node);
  if (converted) {
    const value = origin(frame, converted, depth + 1);
    if (node.nodeType !== 'FunctionCall') return value;
    return { ...value, address: value.address && address(node.typeDescriptions?.typeString || elementary(callable(node))) };
  }
  if (node.nodeType === 'Identifier') {
    if (builtin(node, 'this') && !context.byName.has('this')) return { kind: 'self' };
    const local = context.local(node);
    if (local) {
      if (context.mutations.has(local)) return UNKNOWN_VALUE;
      const bound = bindings.get(local);
      return bound?.value || origin(frame, context.initializers.get(local), depth + 1);
    }
    return stateField(frame, node) ? OTHER_VALUE : UNKNOWN_VALUE;
  }
  if (node.nodeType === 'MemberAccess') {
    if (builtin(node.expression, 'msg') && !context.byName.has('msg'))
      return node.memberName === 'sender' ? { kind: 'sender' } : OTHER_VALUE;
    if (['block', 'tx'].some((name) => builtin(node.expression, name) && !context.byName.has(name))) return OTHER_VALUE;
  }
  if (['MemberAccess', 'IndexAccess'].includes(node.nodeType)) {
    const base = origin(frame, node.expression || node.baseExpression, depth + 1);
    if (!syntax && typeId(node).startsWith('t_type_')) return OTHER_VALUE;
    if (base === OTHER_VALUE) return OTHER_VALUE;
  }
  return UNKNOWN_VALUE;
}

function stateField(frame, node) {
  const { project, method, chain } = frame;
  if (method.view.mode === 'typed') {
    const found = project.resolve(method.view, node);
    return found?.node.stateVariable && chain.includes(found.owner) ? found.node : null;
  }
  if (routine(method).byName.has(writtenName(node))) return null;
  return method.owner?.children.find(({ node: field }) =>
    field.nodeType === 'VariableDeclaration' && field.name === writtenName(node))?.node;
}

function arrayOperation(frame, head) {
  if (head?.nodeType !== 'MemberAccess' || !['push', 'pop'].includes(head.memberName)) return false;
  if (frame.method.view.mode === 'typed') return /^t_function_(?:arraypush|arraypop|bytearraypush|bytearraypop)_/.test(typeId(head));
  const base = head.expression;
  if (base?.nodeType !== 'Identifier') return false;
  const declaration = routine(frame.method).local(base) || stateField(frame, base);
  return declaration?.typeName?.nodeType === 'ArrayTypeName' || elementary(declaration) === 'bytes';
}

function syntaxAddressCall(frame, head) {
  if (head?.nodeType !== 'MemberAccess' ||
      !['call', 'callcode', 'delegatecall', 'staticcall', 'send', 'transfer'].includes(head.memberName)) return false;
  const base = head.expression;
  if (base?.nodeType === 'FunctionCall') {
    const cast = callable(base);
    return cast?.nodeType === 'ElementaryTypeNameExpression' && ['address', 'payable'].includes(elementary(cast));
  }
  if (base?.nodeType !== 'Identifier') return false;
  const declaration = routine(frame.method).local(base) || stateField(frame, base);
  return declaration?.typeName?.nodeType === 'ElementaryTypeName' && address(elementary(declaration));
}

function target(frame, node, depth = 0) {
  if (!node || depth > MAX_DEPTH) return UNKNOWN_TARGET;
  const { method, bindings } = frame;
  const context = routine(method);
  const syntax = method.view.mode === 'syntax';
  if (node.nodeType === 'Identifier') {
    const local = context.local(node);
    if (local) {
      if (local.storageLocation !== 'storage') return null;
      if (context.mutations.has(local)) return UNKNOWN_TARGET;
      const bound = bindings.get(local);
      return bound ? bound.storage : target(frame, context.initializers.get(local), depth + 1);
    }
    const field = stateField(frame, node);
    if (field && !field.constant && field.mutability !== 'immutable') return { field, keys: [], implicitIndex: false };
    return !field && (syntax && !context.byName.get(node.name) || !syntax && /\bstorage\b/.test(node.typeDescriptions?.typeString || ''))
      ? UNKNOWN_TARGET : null;
  }
  if (['MemberAccess', 'IndexAccess', 'IndexRangeAccess'].includes(node.nodeType)) {
    const base = target(frame, node.expression || node.baseExpression, depth + 1);
    if (!base || base === UNKNOWN_TARGET || node.nodeType === 'MemberAccess') return base;
    return { ...base, keys: [...base.keys, origin(frame, node.indexExpression)] };
  }
  if (node.nodeType === 'FunctionCall' && !node.arguments.length && arrayOperation(frame, callable(node))) {
    const base = target(frame, callable(node).expression, depth + 1);
    return !base || base === UNKNOWN_TARGET ? base : { ...base, implicitIndex: true };
  }
  const grouped = node.nodeType === 'TupleExpression' && sourceArgument(node);
  if (grouped) return target(frame, grouped, depth + 1);
  return syntax || /\bstorage\b/.test(node.typeDescriptions?.typeString || '') ? UNKNOWN_TARGET : null;
}

function accessIdentity(frame, node) {
  if (!node) return null;
  switch (node.nodeType) {
    case 'Identifier': {
      const declaration = routine(frame.method).local(node) || stateField(frame, node);
      return declaration ? ['declaration', declaration.id] : builtin(node, node.name) && ['msg', 'this'].includes(node.name)
        ? ['builtin', node.name] : null;
    }
    case 'Literal': return ['literal', node.kind, node.value, node.hexValue];
    case 'MemberAccess': {
      const base = accessIdentity(frame, node.expression);
      return base ? ['member', base, node.memberName] : null;
    }
    case 'IndexAccess': {
      const base = accessIdentity(frame, node.baseExpression), index = accessIdentity(frame, node.indexExpression);
      return base && index ? ['index', base, index] : null;
    }
    default: return null;
  }
}

function operation(frame, node, place, rhs) {
  if (node.operator === 'delete') return 'Deletes';
  if (['++', '+='].includes(node.operator)) return 'Increments';
  if (['--', '-='].includes(node.operator)) return 'Decrements';
  if (node.operator !== '=' || rhs?.nodeType !== 'BinaryOperation' || !['+', '-'].includes(rhs.operator)) return null;
  const destination = accessIdentity(frame, place);
  if (!destination) return null;
  const matches = (part) => JSON.stringify(destination) === JSON.stringify(accessIdentity(frame, part));
  if (matches(rhs.leftExpression) || rhs.operator === '+' && matches(rhs.rightExpression))
    return rhs.operator === '+' ? 'Increments' : 'Decrements';
  return null;
}

function analyze(project, receiver, entry, flags, seen) {
  const { chain, incomplete } = project.lineage(receiver);
  flags.inheritanceUnresolved = incomplete || !chain.includes(entry.owner);
  flags.syntaxLimited = [receiver, entry, ...chain].some(({ view }) => view.mode === 'syntax');
  let contexts = 0;

  function mark(name, identity, direct) {
    seen.reachable[name].add(identity);
    if (direct) seen.direct[name].add(identity);
  }

  function add(name, frame, node, direct) {
    const { path, start, end } = frame.method.view.location(node);
    mark(name, JSON.stringify([path, start, end]), direct);
  }

  function write(frame, node, place, rhs, direct, array) {
    if (node.operator === '=' && place?.nodeType === 'Identifier' &&
        routine(frame.method).local(place)?.storageLocation === 'storage') return;
    const destination = target(frame, place);
    if (destination === UNKNOWN_TARGET) {
      flags.storageUnresolved = true;
      return;
    }
    if (!destination) return;
    add('StorageWrites', frame, node, direct);
    mark('DistinctStorageRoots', destination.field, direct);
    const kinds = new Set(destination.keys.map(({ kind }) => kind));
    for (const kind of ['Parameter', 'Sender', 'Self', 'Other', 'Unknown']) {
      if (kinds.has(kind.toLowerCase())) add(kind + 'KeyWrites', frame, node, direct);
    }
    if (kinds.has('unknown')) flags.storageUnresolved = true;
    const parameterAddress = destination.keys.some((value) => value.kind === 'parameter' && value.address);
    if (parameterAddress) add('ParameterAddressKeyWrites', frame, node, direct);
    const change = operation(frame, node, place, rhs);
    if (change) add(change, frame, node, direct);
    if (kinds.has('parameter')) {
      if (change) add('ParameterKey' + change, frame, node, direct);
      if (node.operator === '=') add('ParameterKeyAssignments', frame, node, direct);
    }
    if (parameterAddress && change === 'Decrements') add('ParameterAddressKeyDecrements', frame, node, direct);
    if (array === 'push') add('Appends', frame, node, direct);
    if (node.operator !== '=') return;
    const value = origin(frame, rhs);
    if (value.zero) {
      add('ZeroAssignments', frame, node, direct);
      if (parameterAddress) add('ParameterAddressKeyZeroAssignments', frame, node, direct);
    }
    const simpleScalar = place.nodeType === 'Identifier' && destination.field.typeName?.nodeType === 'ElementaryTypeName' &&
      !['bytes', 'string'].includes(elementary(destination.field));
    const arrayLength = place.memberName === 'length' && /^t_(?:array|bytes)_/.test(typeId(place.expression));
    if (!destination.keys.length && !destination.implicitIndex && !arrayLength && (scalar(place) || simpleScalar)) {
      add('ScalarAssignments', frame, node, direct);
      if (value.kind === 'parameter') add('ParameterValueScalarAssignments', frame, node, direct);
    }
  }

  function helper(frame, head, kind, count) {
    const { method } = frame;
    if (method.view.mode === 'syntax') {
      if (!['Identifier', 'IdentifierPath'].includes(head?.nodeType) || routine(method).byName.has(writtenName(head))) return null;
      const matches = method.owner?.children.filter(({ node }) => node.nodeType === kind &&
        node.name === writtenName(head) && params(node).length === count) || [];
      return matches.length === 1 && (matches[0].node.visibility === 'private' || chain.length === 1 && !incomplete) ? matches[0] : null;
    }
    const resolved = project.resolve(method.view, head);
    if (resolved?.node.nodeType !== kind || !resolved.node.body) return null;
    if (!resolved.owner) return resolved;
    if (!chain.includes(resolved.owner)) return null;
    if (head.nodeType === 'MemberAccess') {
      const qualifier = project.resolve(method.view, head.expression);
      if (qualifier?.node.nodeType === 'ContractDefinition' && chain.includes(qualifier)) return resolved;
      if (builtin(head.expression, 'super') && method.owner === receiver && !incomplete) return resolved;
      return null;
    }
    if (resolved.node.visibility === 'private') return resolved;
    if (incomplete || chain.slice(0, chain.indexOf(resolved.owner)).some((owner) => owner.children.some(({ node }) =>
      node.nodeType === kind && node.name === resolved.node.name))) return null;
    return resolved;
  }

  function invoke(frame, resolved, args, names, stack) {
    if (!resolved?.node.body || stack.includes(resolved) || stack.length >= MAX_DEPTH || contexts >= MAX_CONTEXTS) {
      flags.helperUnresolved = true;
      return;
    }
    const formals = params(resolved.node);
    const ordered = names?.length ? formals.map((formal) => args[names.indexOf(formal.name)]) : args;
    if (formals.length !== ordered.length || ordered.some((arg) => !arg)) {
      flags.helperUnresolved = true;
      return;
    }
    const bindings = new Map(formals.map((formal, i) => [formal, {
      value: origin(frame, ordered[i]),
      storage: formal.storageLocation === 'storage' ? target(frame, ordered[i]) || UNKNOWN_TARGET : null,
    }]));
    inspect({ ...frame, method: resolved, bindings }, [...stack, resolved]);
  }

  function call(frame, node, direct, stack) {
    if (node.kind && node.kind !== 'functionCall') return;
    let head = callable(node);
    while (head?.nodeType === 'FunctionCall' && /^t_function_(?:setgas|setvalue)_/.test(typeId(head.expression)))
      head = callable(head).expression;
    const kind = typeId(head);
    if (head?.nodeType === 'NewExpression') {
      if (head.typeName.nodeType === 'UserDefinedTypeName') add('ContractCreations', frame, node, direct);
      return;
    }
    if (arrayOperation(frame, head)) {
      write(frame, node, head.expression, null, direct, head.memberName);
      return;
    }
    const knownAddressCall = frame.method.view.mode === 'syntax' && syntaxAddressCall(frame, head);
    if (EXTERNAL_CALL.test(kind) || knownAddressCall) {
      add('ExternalCalls', frame, node, direct);
      if (/^t_function_(?:barecallcode|baredelegatecall|delegatecall)_/.test(kind) ||
          knownAddressCall && ['callcode', 'delegatecall'].includes(head.memberName)) flags.storageUnresolved = true;
      return;
    }
    const context = routine(frame.method);
    if (frame.method.view.mode === 'syntax') {
      const parent = context.parents.get(node);
      if (head?.nodeType === 'ElementaryTypeNameExpression' || parent?.eventCall === node || parent?.errorCall === node) return;
      if (head?.nodeType === 'Identifier' && SYNTAX_BUILTINS.has(head.name) && !context.byName.has(head.name) ||
          head?.nodeType === 'MemberAccess' && builtin(head.expression, 'abi') && !context.byName.has('abi')) return;
      if (head?.nodeType === 'MemberAccess') flags.externalCallUnresolved = true;
    } else if (kind && !/^t_function_internal_/.test(kind)) {
      if (/^t_function_(?:declaration|metatype)_/.test(kind)) flags.helperUnresolved = true;
      return;
    }
    invoke(frame, helper(frame, head, 'FunctionDefinition', node.arguments.length), node.arguments, node.names, stack);
  }

  function scan(frame, root, direct, stack) {
    for (const node of walk(root)) {
      if (node.nodeType === 'Assignment') {
        for (const [place, rhs] of assignments(node.leftHandSide, node.rightHandSide)) write(frame, node, place, rhs, direct);
      } else if (node.nodeType === 'UnaryOperation' && MUTATIONS.has(node.operator)) {
        for (const place of places(node.subExpression)) write(frame, node, place, null, direct);
      } else if (node.nodeType === 'FunctionCall') call(frame, node, direct, stack);
      else if (node.nodeType === 'InlineAssembly') {
        flags.storageUnresolved = true;
        flags.externalCallUnresolved = true;
      }
    }
  }

  function inspect(frame, stack) {
    contexts++;
    flags.syntaxLimited ||= frame.method.view.mode === 'syntax';
    scan(frame, frame.method.node.body, stack.length === 1, stack);
    for (const modifier of frame.method.node.modifiers || []) {
      const args = modifier.arguments || [];
      for (const argument of args) scan(frame, argument, false, stack);
      invoke(frame, helper(frame, modifier.modifierName, 'ModifierDefinition', args.length), args, null, stack);
    }
  }

  const bindings = new Map(params(entry.node).map((parameter) => [parameter, {
    value: { kind: 'parameter', address: address(elementary(parameter)) },
    storage: UNKNOWN_TARGET,
  }]));
  inspect({ project, method: entry, chain, bindings }, [entry]);
}

function makeFeatures(views) {
  const project = index(views);
  return ({ entry, receiverDeclaration }) => {
    const flags = Object.fromEntries(STATUS.map((name) => [name, false]));
    const seen = Object.fromEntries(['direct', 'reachable'].map((scope) =>
      [scope, Object.fromEntries(COUNTS.map((name) => [name, new Set()]))]));
    const receiver = project.at(receiverDeclaration), method = project.at(entry);
    if (receiver?.node.nodeType !== 'ContractDefinition' || method?.node.nodeType !== 'FunctionDefinition' ||
        !method.owner || !method.node.body) flags.entryUnavailable = true;
    else analyze(project, receiver, method, flags, seen);
    return { ...flags, unknown: Object.values(flags).some(Boolean), ...Object.fromEntries(
      Object.entries(seen).flatMap(([scope, counts]) => Object.entries(counts).map(([name, sites]) => [scope + name, sites.size]))),
    };
  };
}

module.exports = { makeFeatures };
