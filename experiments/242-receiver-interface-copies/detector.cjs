'use strict';

const { callable, walk } = require('../73-smt-path-feasibility/ast.cjs');
const { keccak256 } = require('../16-gt-evidence-sufficiency-audit/environment/solcjs/node_modules/js-sha3');
const { parseSources } = require('../116-cross-contract-source-authorization/source-ast.cjs');

const EXTERNAL = new Set(['external', 'public']);
const LOW_LEVEL = new Set(['call', 'delegatecall', 'staticcall', 'callcode']);
const METHODS = new Set(['FunctionDefinition', 'ModifierDefinition']);
const NAME_NODES = new Set(['Identifier', 'IdentifierPath', 'UserDefinedTypeName']);
const OWNERS = new Set(['Block', 'UncheckedBlock', 'ForStatement', 'TryCatchClause']);
const MAX_ORIGIN_DEPTH = 8;
const MAX_CONTEXTS = 64;

const nameOf = (node) => node?.name || node?.namePath || node?.pathNode?.name || '';
const shortName = (node) => nameOf(node).split('.').at(-1);
const locKey = ({ path, start }) => JSON.stringify([path, start]);
const byLocation = (a, b) => a.path.localeCompare(b.path) || a.start - b.start;
function distinct(items, key = (item) => item) {
  const seen = new Set();
  return items.filter((item) => {
    const identity = key(item);
    if (seen.has(identity)) return false;
    seen.add(identity);
    return true;
  });
}
const sole = (items) => items.length === 1 ? items[0] : null;
const params = (node) => node?.parameters?.parameters || [];
const selector = (sig) => '0x' + keccak256(sig).slice(0, 8);
const hexSelector = (node) => {
  const value = node?.value || (node?.kind === 'hexString' ? node.hexValue : '');
  if (typeof value !== 'string') return null;
  const match = /^(?:0x)?([\da-f]{8})$/i.exec(value);
  return match && '0x' + match[1].toLowerCase();
};
const baseVariable = (node) => {
  while (node?.nodeType === 'IndexAccess') node = node.baseExpression;
  return node;
};

function index(views) {
  const records = new Map(), contractNames = new Map(), typeNames = new Map();
  const contracts = [], methods = [];
  function make(view, node, owner, method) {
    const location = view.location(node);
    const record = { view, node, owner, method, location, key: locKey(location) };
    records.set(record.key, record);
    return record;
  }
  function add(map, name, record) {
    if (!map.has(name)) map.set(name, []);
    map.get(name).push(record);
  }
  for (const view of views) {
    const parents = new Map();
    for (const node of walk(view.tree)) {
      for (const value of Object.values(node).flat())
        if (value?.nodeType) parents.set(value, node);
    }
    view.parents = parents;
    for (const top of view.tree.nodes) {
      if (top.nodeType !== 'ContractDefinition') {
        if (['StructDefinition', 'EnumDefinition', 'UserDefinedValueTypeDefinition'].includes(top.nodeType))
          add(typeNames, top.name, make(view, top));
        continue;
      }
      const contract = make(view, top);
      Object.assign(contract, { methods: [], state: new Map(), types: new Map(), production: view.production(top) });
      add(contractNames, top.name, contract);
      contracts.push(contract);
      for (const node of top.nodes) {
        const record = make(view, node, contract);
        if (node.nodeType === 'VariableDeclaration') contract.state.set(node.name, record);
        if (['StructDefinition', 'EnumDefinition', 'UserDefinedValueTypeDefinition'].includes(node.nodeType)) {
          contract.types.set(node.name, record);
          add(typeNames, node.name, record);
        }
        if (!METHODS.has(node.nodeType)) continue;
        Object.assign(record, {
          production: view.production(node),
          internal: [],
          calls: [],
          locals: [],
          returns: [],
        });
        contract.methods.push(record);
        methods.push(record);
        const argumentsList = params(node);
        for (const variable of walk(node)) {
          if (variable.nodeType === 'Return') record.returns.push(variable.expression);
          if (variable.nodeType !== 'VariableDeclaration') continue;
          const declaration = make(view, variable, contract, record);
          declaration.parameter = argumentsList.indexOf(variable);
          record.locals.push(declaration);
        }
      }
    }
  }
  function astRef(context, node) {
    if (!node) return null;
    const ref = context.view.references.get(node.referencedDeclaration ?? node.pathNode?.referencedDeclaration);
    return ref ? records.get(locKey(ref)) : null;
  }
  function named(context, key, names) {
    const options = names.get(key.split('.').at(-1)) || [];
    if (key.includes('.')) {
      const owner = key.split('.').at(-2);
      const nested = sole(options.filter((option) => option.owner?.node.name === owner));
      if (nested) return nested;
    }
    return sole(options.filter((option) => option.view === context.view)) || sole(options);
  }
  function classOf(context, type) {
    const exact = astRef(context, type);
    if (exact) return exact.node.nodeType === 'ContractDefinition' ? exact : null;
    return named(context, nameOf(type), contractNames);
  }
  function bases(contract, seen = new Set()) {
    if (seen.has(contract)) return [];
    seen.add(contract);
    const linearized = contract.node.linearizedBaseContracts?.slice(1)
      .map((id) => contract.view.references.get(id))
      .filter(Boolean)
      .map((loc) => records.get(locKey(loc)))
      .filter(Boolean);
    return linearized?.length ? [contract, ...linearized] : [contract, ...distinct(
      [...contract.node.baseContracts].reverse()
        .map((base) => classOf(contract, base.baseName))
        .filter(Boolean)
        .flatMap((parent) => bases(parent, seen))
    )];
  }
  for (const contract of contracts) contract.bases = bases(contract);

  function typeRecord(context, type) {
    return astRef(context, type) ||
      context.owner?.bases?.map((base) => base.types.get(shortName(type))).find(Boolean) ||
      named(context, nameOf(type), typeNames);
  }
  function typeLabel(context, type, abi = false, seen = new Set()) {
    if (!type) return '?';
    switch (type.nodeType) {
      case 'ElementaryTypeName':
        return ({ uint: 'uint256', int: 'int256', byte: 'bytes1', fixed: 'fixed128x18',
          ufixed: 'ufixed128x18', 'address payable': 'address' })[type.name] || type.name;
      case 'ArrayTypeName': {
        const len = type.length ? context.view.location(type.length) : null;
        return typeLabel(context, type.baseType, abi, seen) +
          '[' + (len ? context.view.text.slice(len.start, len.end).replace(/\s/g, '') : '') + ']';
      }
      case 'FunctionTypeName':
        return 'function';
      case 'UserDefinedTypeName': {
        if (!abi) return nameOf(type);
        const declaration = typeRecord(context, type);
        if (classOf(context, type)) return 'address';
        if (!declaration || seen.has(declaration)) return '?';
        if (declaration.node.nodeType === 'EnumDefinition') return 'uint8';
        if (declaration.node.nodeType === 'UserDefinedValueTypeDefinition')
          return typeLabel(declaration, declaration.node.underlyingType, abi, seen);
        if (declaration.node.nodeType === 'StructDefinition') {
          const members = declaration.node.members.map((member) =>
            typeLabel(declaration, member.typeName, abi, new Set([...seen, declaration])));
          return '(' + members.join(',') + ')';
        }
        return '?';
      }
      case 'Mapping':
        return 'mapping(' + typeLabel(context, type.keyType, abi, seen) +
          '=>' + typeLabel(context, type.valueType, abi, seen) + ')';
      default:
        return '?';
    }
  }
  function isConstructor(node) {
    return node.kind === 'constructor' || node.isConstructor;
  }
  for (const method of methods) {
    const node = method.node;
    method.name = isConstructor(node) ? 'constructor' : node.name || node.kind;
    method.signature = method.name + '(' + params(node).map((arg) => typeLabel(method, arg.typeName)).join(',') + ')';
    const abiSignature = method.name + '(' + params(node).map((arg) => typeLabel(method, arg.typeName, true)).join(',') + ')';
    method.abiSignature = abiSignature.includes('?') ? null : abiSignature;
    method.selector = node.functionSelector ? '0x' + node.functionSelector :
      method.abiSignature && node.name && !isConstructor(node) ? selector(method.abiSignature) : null;
    method.isPublic = node.nodeType === 'FunctionDefinition' && EXTERNAL.has(node.visibility) &&
      !isConstructor(node) && !!node.name;
    method.root = method.production && method.owner.node.contractKind === 'contract' && !!node.body &&
      (EXTERNAL.has(node.visibility) || isConstructor(node));
  }

  function scope(method, declaration, use) {
    const parent = method.view.parents.get(declaration.node);
    let scopeNode = parent;
    while (scopeNode && scopeNode !== method.node && !OWNERS.has(scopeNode.nodeType))
      scopeNode = method.view.parents.get(scopeNode);
    if (!scopeNode || scopeNode === method.node)
      return method.location;
    const scope = method.view.location(scopeNode);
    return scope.start <= use.start && use.start < scope.end ? scope : null;
  }
  function variable(method, node) {
    const exact = astRef(method, node);
    if (exact?.node.nodeType === 'VariableDeclaration') return exact;
    if (method.view.mode === 'typed' && node?.referencedDeclaration != null) return null;
    if (!NAME_NODES.has(node?.nodeType)) return null;
    const use = method.view.location(node);
    const locals = (method.locals || [])
      .filter((v) => v.node.name === nameOf(node) && v.location.start <= use.start && scope(method, v, use))
      .sort((a, b) => b.location.start - a.location.start);
    return locals[0] || method.owner.bases.map((base) => base.state.get(nameOf(node))).find(Boolean);
  }
  function memberClass(method, node) {
    if (!node) return null;
    if (node.name === 'this') return method.owner;
    if (node.nodeType === 'FunctionCall')
      return classOf(method, callable(node).typeName || callable(node));
    const typed = /^contract ([\w.]+)/.exec(node.typeDescriptions?.typeString || '');
    if (typed) {
      const declaration = variable(method, node);
      const exact = declaration && classOf(declaration, declaration.node.typeName);
      return exact || named(method, typed[1], contractNames);
    }
    if (node.nodeType === 'NewExpression') return classOf(method, node.typeName);
    let type, declaration;
    if (node.nodeType === 'IndexAccess') {
      declaration = variable(method, node.baseExpression);
      type = declaration?.node.typeName?.valueType || declaration?.node.typeName?.baseType;
    } else if (node.nodeType === 'MemberAccess') {
      const expression = variable(method, node.expression);
      const member = expression && typeRecord(expression, expression.node.typeName)?.node.members
        ?.find((candidate) => candidate.name === node.memberName);
      declaration = expression;
      type = member?.typeName;
    } else {
      declaration = variable(method, node);
      type = declaration?.node.typeName;
    }
    return type ? classOf(declaration, type) : null;
  }
  function functionChoices(chain, predicate) {
    const options = chain.flatMap((owner) => owner.methods.filter(predicate));
    return distinct(options, (method) => method.signature);
  }
  function localTarget(method, head, args, modifier = false) {
    const qualified = head.nodeType === 'MemberAccess' && classOf(method, head.expression);
    const superCall = head.nodeType === 'MemberAccess' && nameOf(head.expression) === 'super';
    const direct = NAME_NODES.has(head.nodeType);
    const qualifiedLocal = qualified && (method.owner.bases.includes(qualified) ||
      qualified.node.contractKind === 'library');
    const extension = /\b(?:internal|bound_to)\b/.test(head.typeDescriptions?.typeString || '');
    if (!direct && !qualifiedLocal && !superCall && !extension) return null;
    const exact = astRef(method, head);
    if (exact?.node.body && METHODS.has(exact.node.nodeType)) return exact;
    const name = head.memberName || shortName(head);
    const chain = superCall ? method.owner.bases.slice(1) : qualifiedLocal ? qualified.bases : method.owner.bases;
    return sole(functionChoices(chain, (target) =>
      target.name === name && !!target.node.body && params(target.node).length === args.length &&
      (target.node.nodeType === 'ModifierDefinition') === modifier));
  }
  function argumentType(method, node) {
    const known = node.typeDescriptions?.typeString;
    if (known && /^(?:uint\d+|int\d+|bool|address|bytes\d*|string)(?:\b|\[)/.test(known))
      return known.replace(/ (?:payable|memory|storage|calldata).*$/, '');
    if (node.nodeType === 'Literal') return node.kind === 'bool' ? 'bool' : null;
    if (node.nodeType === 'MemberAccess' && node.expression.name === 'msg')
      return ({ sender: 'address', value: 'uint256', data: 'bytes', sig: 'bytes4' })[node.memberName] || null;
    const field = variable(method, node);
    if (field) return typeLabel(field, field.node.typeName, true);
    if (node.nodeType === 'BinaryOperation') {
      const left = argumentType(method, node.leftExpression), right = argumentType(method, node.rightExpression);
      if (left === right) return left;
      if (node.leftExpression.nodeType === 'Literal') return right;
      if (node.rightExpression.nodeType === 'Literal') return left;
    }
    if (node.nodeType === 'FunctionCall' && callable(node).nodeType === 'ElementaryTypeNameExpression')
      return typeLabel(method, callable(node).typeName, true);
    return null;
  }
  return { contracts, methods, astRef, classOf, memberClass, variable, localTarget,
    functionChoices, typeLabel, argumentType };
}

function evidence(method, node = method.node, kind) {
  return { receiver: method.owner.node.name, signature: method.signature,
    entry: method.location, site: method.view.location(node), ...(kind && { kind }) };
}

function append(map, key, value) {
  if (!map.has(key)) map.set(key, []);
  map.get(key).push(value);
}

function collect(project) {
  const incoming = new Map(), assignments = new Map();
  for (const contract of project.contracts) {
    for (const field of contract.state.values()) {
      if (field.node.value) {
        append(assignments, field, { method: null, expression: field.node.value, location: field.location });
      }
    }
  }
  for (const method of project.methods) {
    if (!method.node.body) continue;
    for (const node of walk(method.node)) {
      if (node.nodeType === 'Assignment' && node.operator === '=') {
        const field = project.variable(method, baseVariable(node.leftHandSide));
        if (field) append(assignments, field, { method, expression: node.rightHandSide, location: method.view.location(node) });
      }
      if (node.nodeType === 'VariableDeclarationStatement' && node.initialValue &&
          node.declarations.filter(Boolean).length === 1) {
        const field = method.locals.find((variable) => variable.node === node.declarations.find(Boolean));
        if (field) append(assignments, field, { method, expression: node.initialValue, location: field.location });
      }
      if (node.nodeType !== 'FunctionCall' && node.nodeType !== 'ModifierInvocation') continue;
      const modifier = node.nodeType === 'ModifierInvocation';
      const head = modifier ? node.modifierName : callable(node);
      const args = node.arguments || [];
      if (!head) continue;
      // Old call syntax represented `.call.value(v)(data)` as nested calls.
      const options = (expr) => {
        if (expr.nodeType !== 'FunctionCall' || expr.expression?.nodeType !== 'MemberAccess' ||
          !['value', 'gas'].includes(expr.expression.memberName)) return expr;
        return options(expr.expression.expression);
      };
      const call = { method, node, head: options(head), args, site: method.view.location(node) };
      const target = project.localTarget(method, call.head, args, modifier);
      if (target) {
        const receiver = call.head.nodeType === 'MemberAccess' ? call.head.expression : null;
        const extension = receiver && target.owner.node.contractKind === 'library' &&
          !project.classOf(method, receiver);
        if (extension) call.args = [receiver, ...args];
        call.target = target;
        call.kind = modifier ? 'modifier' : 'internal';
        method.internal.push(call);
        append(incoming, target, call);
      } else if (call.head.nodeType === 'MemberAccess') {
        method.calls.push(call);
      }
    }
  }
  return { incoming, assignments };
}

const locationEvidence = (record, kind, site = record.location) => ({
  receiver: record.owner.node.name,
  signature: record.signature || record.node.name,
  entry: record.location,
  site,
  kind,
});
const isConcrete = (owner) => owner.node.contractKind === 'contract' &&
  !owner.node.abstract && owner.node.fullyImplemented !== false;
const evidenceKey = (item) => item.kind + '|' + locKey(item.entry) + '|' + locKey(item.site);
// Common Solidity interface naming gives a source-level implementation hypothesis.
function conventionalInterface(interfaceName, contractName) {
  return interfaceName.length > 1 && /^i/i.test(interfaceName) &&
    interfaceName.slice(1).toLowerCase() === contractName.toLowerCase();
}

function resolver(project, assignments) {
  function definitions(field, method, node, context) {
    if (!field) return [];
    const { start } = method.view.location(node);
    if (field.parameter >= 0 && context.has(field.method)) {
      const invocation = context.get(field.method);
      if (invocation.args[field.parameter])
        return [{ method: invocation.method, expression: invocation.args[field.parameter],
          via: [evidence(invocation.method, invocation.node, 'argument_binding')] }];
    }
    return (assignments.get(field) || []).filter((assignment) =>
      assignment.method !== method || assignment.location.start < start)
      .filter((assignment) => !field.method || assignment.method === method)
      .map((assignment) => ({
        method: assignment.method || field,
        expression: assignment.expression,
        via: [locationEvidence(field, 'configuration_declaration'),
          ...(assignment.method ? [locationEvidence(assignment.method, 'configuration_assignment',
            assignment.location)] : [])],
      }));
  }
  function selectors(method, node, context, depth = 0) {
    if (!node || depth > MAX_ORIGIN_DEPTH) return [];
    const deeper = (expression) => selectors(method, expression, context, depth + 1);
    const literal = hexSelector(node);
    if (literal) return [{ selector: literal, via: [] }];
    if (node.nodeType === 'MemberAccess' && node.memberName === 'selector') {
      const expr = node.expression;
      const target = project.astRef(method, expr);
      const owner = expr.nodeType === 'MemberAccess' &&
        (project.classOf(method, expr.expression) || project.memberClass(method, expr.expression));
      const declared = target?.selector ? target : owner && sole(project.functionChoices(owner.bases,
        (candidate) => candidate.name === expr.memberName && !!candidate.selector));
      return declared ? [{ selector: declared.selector, contract: declared.owner,
        via: [evidence(declared, declared.node, 'selector_declaration')] }] : [];
    }
    if (node.nodeType === 'FunctionCall') {
      const head = callable(node), first = node.arguments[0];
      if (head.nodeType === 'MemberAccess' && nameOf(head.expression) === 'abi') {
        if (head.memberName === 'encodeWithSignature' && first?.kind === 'string')
          return [{ selector: selector(first.value), via: [] }];
        if (head.memberName === 'encodeCall' && first?.nodeType === 'MemberAccess') {
          const base = project.classOf(method, first.expression) || project.memberClass(method, first.expression);
          const options = base ? project.functionChoices(base.bases,
            (target) => target.name === first.memberName && !!target.selector) : [];
          const target = project.astRef(method, first) || sole(options);
          if (target?.selector) return [{ selector: target.selector, contract: target.owner,
            via: [evidence(target, target.node, 'selector_declaration')] }];
        }
        if (['encodeWithSelector', 'encodePacked'].includes(head.memberName)) return deeper(first);
      }
      if (head.nodeType === 'ElementaryTypeNameExpression' && head.typeName?.name === 'bytes4') {
        if (first?.nodeType === 'FunctionCall' && ['keccak256', 'sha3'].includes(nameOf(callable(first))) &&
            first.arguments[0]?.kind === 'string')
          return [{ selector: selector(first.arguments[0].value), via: [] }];
        return deeper(first);
      }
      return returnFacts(method, node, context, depth, selectors);
    }
    if (node.nodeType === 'Conditional') return [...deeper(node.trueExpression), ...deeper(node.falseExpression)];
    if (node.nodeType === 'TupleExpression' && node.components.length === 1) return deeper(node.components[0]);
    return definitions(project.variable(method, node), method, node, context).flatMap((definition) =>
      selectors(definition.method, definition.expression, context, depth + 1)
        .map((fact) => ({ ...fact, via: [...definition.via, ...fact.via] })));
  }

  function returnFacts(method, node, context, depth, process) {
    const target = project.localTarget(method, callable(node), node.arguments);
    if (!target || context.has(target)) return [];
    const nested = new Map(context).set(target, { method, args: node.arguments, node });
    return target.returns.flatMap((returned) =>
      process(target, returned, nested, depth + 1).map((fact) => ({
        ...fact, via: [evidence(target, returned, 'return_binding'), ...fact.via],
      })));
  }

  function receivers(method, node, context, depth = 0) {
    if (!node || depth > MAX_ORIGIN_DEPTH) return [];
    const deeper = (expression) => receivers(method, expression, context, depth + 1);
    const type = project.memberClass(method, node);
    const field = project.variable(method, baseVariable(node));
    const declaration = field ? [locationEvidence(field, 'receiver_declaration')] : [];
    const declared = type ? [{ contract: type, resolution: 'declared_type', via: declaration }] : [];
    if (node.name === 'this') return [];
    if (node.nodeType === 'FunctionCall') {
      const head = callable(node), first = node.arguments[0];
      if (head.nodeType === 'NewExpression') {
        const contract = project.classOf(method, head.typeName);
        return contract ? [{ contract, resolution: 'construction_origin',
          allocation: method.view.location(node),
          via: [locationEvidence(method, 'receiver_creation', method.view.location(node))] }] : [];
      }
      if (type || head.nodeType === 'ElementaryTypeNameExpression' || /^(?:address|payable)$/.test(nameOf(head))) {
        const derived = deeper(first);
        if (derived.length) return derived;
        return declared;
      }
      return [...declared, ...returnFacts(method, node, context, depth, receivers)];
    }
    if (node.nodeType === 'Conditional') return [...deeper(node.trueExpression), ...deeper(node.falseExpression)];
    if (node.nodeType === 'TupleExpression' && node.components.length === 1) return deeper(node.components[0]);
    const derived = definitions(field, method, node, context).flatMap((definition) =>
      receivers(definition.method, definition.expression, context, depth + 1)
        .map((fact) => ({ ...fact, via: [...declaration, ...definition.via, ...fact.via] })));
    // A type annotation remains useful where a configuration assignment contains only an address.
    return derived.length ? derived : declared;
  }
  function configuration(method, node, context, depth = 0) {
    if (!node || depth > MAX_ORIGIN_DEPTH) return [];
    if (node.nodeType === 'FunctionCall') {
      const head = callable(node);
      if (head.nodeType === 'ElementaryTypeNameExpression' || NAME_NODES.has(head.nodeType))
        return configuration(method, node.arguments[0], context, depth + 1);
    }
    const field = project.variable(method, baseVariable(node));
    if (!field) return [];
    return [locationEvidence(field, 'receiver_declaration'), ...definitions(field, method, node, context)
      .flatMap((definition) => definition.via)];
  }
  return { receivers, selectors, configuration };
}

function entryChoices(project, call, receiver, expected, lowLevel) {
  const declared = receiver.contract;
  const sought = (target) => target.isPublic && (expected
    ? target.selector === expected
    : target.name === call.head.memberName && params(target.node).length === call.args.length);
  const compatible = (target) => target.node.body && sought(target);
  const implementation = (owner) => sole(project.functionChoices(owner.bases, compatible));
  if (isConcrete(declared)) {
    const target = implementation(declared);
    return target ? [{ owner: declared, target, resolution: receiver.resolution }] : [];
  }
  if (declared.node.contractKind !== 'interface' && declared.node.contractKind !== 'contract') return [];
  if (!project.functionChoices(declared.bases, sought).length) return [];
  const concrete = project.contracts.filter((owner) => isConcrete(owner) && owner.production);
  const explicit = concrete.filter((owner) => owner.bases.includes(declared));
  const compatibleSurface = concrete.filter((owner) => {
    if (lowLevel && receiver.resolution === 'selector_type_hypothesis') return false;
    const declaredSurface = project.functionChoices(declared.bases, (target) => target.isPublic);
    return declaredSurface.length > 0 && declaredSurface.every((method) =>
      method.selector && project.functionChoices(owner.bases,
        (target) => target.isPublic && target.selector === method.selector).length > 0);
  });
  const nominal = concrete.filter((owner) =>
    conventionalInterface(declared.node.name, owner.node.name) &&
    project.functionChoices(declared.bases, sought).some((entry) =>
      entry.selector && project.functionChoices(owner.bases,
        (target) => target.isPublic && target.selector === entry.selector).length === 1));
  const options = explicit.length ? explicit : compatibleSurface.length ? compatibleSurface : nominal;
  return options.map((owner) => ({
    owner, target: implementation(owner),
    resolution: receiver.resolution === 'selector_type_hypothesis' ? receiver.resolution :
      explicit.length ? 'interface_implementation' :
      compatibleSurface.length ? 'compatible_interface' : 'partial_interface_hypothesis',
  })).filter((record) => record.target);
}

function unresolvedImportChoices(project, call) {
  const expression = call.head.expression;
  if (expression.nodeType !== 'FunctionCall' || expression.arguments.length !== 1) return [];
  const cast = callable(expression);
  if (!NAME_NODES.has(cast.nodeType) || project.classOf(call.method, cast)) return [];
  const interfaceName = shortName(cast);
  const imports = call.method.view.tree.nodes.filter((node) => node.nodeType === 'ImportDirective');
  const imported = imports.find((node) => {
    if (node.symbolAliases?.length)
      return node.symbolAliases.some(({ foreign, local }) => (local || nameOf(foreign)) === interfaceName);
    return node.file?.split('/').at(-1) === interfaceName + '.sol';
  });
  if (!imported) return [];
  const names = project.contracts.filter((owner) => isConcrete(owner) && owner.production &&
    conventionalInterface(interfaceName, owner.node.name));
  const owner = sole(names);
  if (!owner) return [];
  const argumentsTypes = call.args.map((arg) => project.argumentType(call.method, arg));
  const choices = project.functionChoices(owner.bases, (target) =>
    target.isPublic && target.node.body && target.name === call.head.memberName &&
    params(target.node).length === call.args.length);
  const target = sole(choices.filter((method) => params(method.node).every((parameter, index) => {
    const found = argumentsTypes[index], required = project.typeLabel(method, parameter.typeName, true);
    return !found || found.includes('?') || required.includes('?') || found === required;
  })));
  if (!target) return [];
  const importSite = call.method.view.location(imported);
  return [{ owner, target, selector: target.selector, resolution: 'imported_interface_hypothesis',
    via: [locationEvidence(call.method, 'receiver_interface_import', importSite)] }];
}

// Flattened source units may each contain the same imported interface. Use the
// common callable surface without treating any of the copies as a deployed address.
function duplicateInterfaceChoices(project, call) {
  const receiver = call.head.expression;
  if (!receiver || call.method.view.mode !== 'syntax') return [];
  let type;
  if (receiver.nodeType === 'FunctionCall' && receiver.arguments.length === 1)
    type = callable(receiver);
  else if (receiver.nodeType === 'Identifier')
    type = project.variable(call.method, receiver)?.node.typeName;
  if (!type || !NAME_NODES.has(type.nodeType)) return [];
  const local = nameOf(type);
  const imports = call.method.view.tree.nodes.filter(n => n.nodeType === 'ImportDirective' && !n.unitAlias);
  const names = imports.flatMap(n => n.symbolAliases?.length
    ? n.symbolAliases.filter(a => (a.local || nameOf(a.foreign)) === local).map(a => nameOf(a.foreign))
    : n.file?.split('/').at(-1) === local + '.sol' ? [local] : []);
  if (new Set(names).size !== 1) return [];
  const copies = project.contracts.filter(c => c.node.name === names[0]);
  if (copies.length < 2 || copies.some(c => c.node.contractKind !== 'interface' ||
      c.view.mode !== 'typed' || c.node.baseContracts.length)) return [];
  const source = c => c.view.text.slice(c.location.start, c.location.end);
  const surface = c => c.methods.filter(m => m.isPublic).map(m => m.node.functionSelector).sort();
  const selectors = surface(copies[0]);
  if (!selectors.length || selectors.some(s => !s) ||
      copies.some(c => source(c) !== source(copies[0]) || surface(c).join() !== selectors.join())) return [];
  const signature = sole(copies[0].methods.filter(m => m.isPublic && m.name === call.head.memberName &&
    params(m.node).length === call.args.length && params(m.node).every((p, i) => {
      const arg = project.argumentType(call.method, call.args[i]);
      return !arg || arg === project.typeLabel(m, p.typeName, true);
    })));
  if (!signature) return [];
  return project.contracts.filter(owner => isConcrete(owner) && owner.production &&
    owner.bases.some(base => copies.includes(base))).flatMap(owner => {
    const target = sole(project.functionChoices(owner.bases, m => m.isPublic &&
      m.node.body && m.selector === signature.selector));
    if (!target) return [];
    return [{owner, target, selector: signature.selector, resolution: 'interface_implementation',
      via: [locationEvidence(signature, 'receiver_interface_method')]}];
  });
}

function origins(method, incoming) {
  const result = [new Map()];
  for (let index = 0; index < result.length && result.length < MAX_CONTEXTS; index++) {
    const context = result[index];
    if (context.size >= MAX_ORIGIN_DEPTH) continue;
    const frame = context.size ? [...context.values()].at(-1).method : method;
    for (const call of incoming.get(frame) || []) {
      if (call.method === method || context.has(call.method) ||
          (!call.method.production && call.method.owner.node.contractKind !== 'library')) continue;
      result.push(new Map(context).set(frame, call));
      if (result.length >= MAX_CONTEXTS) break;
    }
  }
  return result;
}

function callRoutes(method, incoming) {
  const ancestors = [], seen = new Set([method]);
  const queue = [method];
  for (const frame of queue) {
    for (const call of incoming.get(frame) || []) {
      if (seen.has(call.method)) continue;
      seen.add(call.method);
      queue.push(call.method);
      ancestors.push(call);
    }
  }
  return { reachable: queue.some((frame) => frame.root), ancestors };
}

function dependency(call, kind = call.kind) {
  return { ...evidence(call.target, call.target.node, kind), from: evidence(call.method, call.node) };
}

function related(method, external) {
  const result = [], seen = new Set([method]);
  const queue = [method];
  for (const frame of queue) {
    for (const call of [...frame.internal, ...(external.get(frame) || [])]) {
      const target = call.target;
      if (seen.has(target)) continue;
      seen.add(target);
      queue.push(target);
      result.push(call);
    }
  }
  return result;
}

function stateContexts(project, assignments) {
  const uses = new Map(), writes = new Map();
  function fieldOf(method, node, depth = 0) {
    if (!node || depth > MAX_ORIGIN_DEPTH) return null;
    const field = project.variable(method, node);
    if (field && !field.method) return field;
    if (field?.node.storageLocation === 'storage') {
      const binding = sole(assignments.get(field) || []);
      if (binding) return fieldOf(method, binding.expression, depth + 1);
    }
    if (node.nodeType === 'IndexAccess') return fieldOf(method, node.baseExpression, depth + 1);
    if (node.nodeType === 'MemberAccess') return fieldOf(method, node.expression, depth + 1);
    return null;
  }
  for (const method of project.methods) {
    if (!method.node.body) continue;
    for (const node of walk(method.node.body)) {
      if (!['Identifier', 'MemberAccess', 'IndexAccess'].includes(node.nodeType)) continue;
      const parent = method.view.parents.get(node);
      if ((parent?.nodeType === 'MemberAccess' && parent.expression === node) ||
          (parent?.nodeType === 'IndexAccess' && parent.baseExpression === node)) continue;
      const field = fieldOf(method, node);
      if (!field) continue;
      const assignment = parent?.nodeType === 'Assignment' && parent.leftHandSide === node;
      const unaryWrite = parent?.nodeType === 'UnaryOperation' && ['++', '--', 'delete'].includes(parent.operator);
      const arrayWrite = parent?.nodeType === 'FunctionCall' && parent.expression === node &&
        ['push', 'pop'].includes(node.memberName);
      if (assignment || unaryWrite || arrayWrite)
        append(writes, method, { method, node: parent, field });
      if (!(assignment && parent.operator === '=') && !(unaryWrite && parent.operator === 'delete'))
        append(uses, field, { method, node });
    }
  }
  return { uses, writes };
}

function receiverConfiguration(owner, project, assignments) {
  function componentType(field, type) {
    if (!type) return false;
    if (type.nodeType === 'Mapping') return componentType(field, type.valueType);
    if (type.nodeType === 'ArrayTypeName') return componentType(field, type.baseType);
    return type.name === 'address' || !!project.classOf(field, type);
  }
  const configuredFields = owner.bases.flatMap((base) => [...base.state.values()])
    .filter((field) => componentType(field, field.node.typeName) && assignments.has(field));
  configuredFields.sort((a, b) => Number(b.node.mutability === 'immutable') -
    Number(a.node.mutability === 'immutable'));
  return configuredFields.flatMap((field) => {
    const bindings = assignments.get(field).filter(({ method }) => !method || method.production);
    bindings.sort((a, b) => Number(b.method?.name === 'constructor') - Number(a.method?.name === 'constructor') ||
      Number(b.method?.root === true) - Number(a.method?.root === true));
    return bindings.map(({ method, location }) => ({
      ...locationEvidence(method || field, 'receiver_configuration', location),
      from: locationEvidence(field, 'configuration_declaration'),
    }));
  });
}

function operationDependencies(method, downstream, state, configuration) {
  const children = downstream.filter((call) => call.method === method);
  const deeper = downstream.filter((call) => call.method !== method);
  const localEffects = [method, ...downstream
    .filter((call) => call.target.owner.bases.includes(method.owner) || method.owner.bases.includes(call.target.owner))
    .map((call) => call.target)];
  const writerFacts = distinct(localEffects.flatMap((frame) => state.writes.get(frame) || []), (write) => write.field.key);
  const declarationAndUses = writerFacts.flatMap((write) => {
    const readers = (state.uses.get(write.field) || []).filter(({ method: reader }) =>
      reader !== write.method && reader.production && (reader.root || reader.owner === method.owner));
    const confirmedReads = distinct(readers, ({ method: reader }) => reader.key)
      .sort((a, b) => Number(b.method.root) - Number(a.method.root))
      .slice(0, 4);
    return [locationEvidence(write.field, 'state_declaration'), ...confirmedReads.map((read) => ({
      ...evidence(read.method, read.node, 'state_reader'),
      from: evidence(write.method, write.node, 'state_writer'),
    }))];
  });
  return [...children.map((call) => dependency(call)), ...configuration, ...declarationAndUses,
    ...deeper.map((call) => dependency(call))];
}

function upstreamDependencies(producer, ancestors, outgoing) {
  const contexts = [producer, ...ancestors];
  const indirect = new Set(contexts.map((call) => call.method));
  return contexts.flatMap((pivot) => {
    const surrounding = [...pivot.method.internal, ...(outgoing.get(pivot.method) || [])];
    const calls = surrounding.filter((call) => call.node !== pivot.node && !indirect.has(call.target));
    const modifiers = calls.filter((call) => call.kind === 'modifier');
    return [
      ...modifiers.flatMap((call) => [dependency(call, 'upstream_modifier'),
        ...[...call.target.internal, ...(outgoing.get(call.target) || [])]
          .map((next) => dependency(next, 'upstream_modifier_call'))]),
      ...calls.filter((call) => call.kind !== 'modifier').map((call) => dependency(call,
        call.site.start < pivot.site.start ? 'upstream_prior_call' : 'upstream_later_call')),
    ];
  });
}

function detect(sources) {
  const { views, unresolved } = parseSources(sources);
  const project = index(views);
  const { incoming, assignments } = collect(project);
  const resolve = resolver(project, assignments);
  const state = stateContexts(project, assignments);
  const calls = project.methods.flatMap((method) => method.calls);
  const outgoing = new Map(), candidateMap = new Map(), byCall = new Map();

  function matches(call, contexts, lowLevel) {
    const targetDeclarations = [];
    const exact = project.astRef(call.method, call.head);
    const encode = call.args[0];
    for (const context of contexts) {
      const selectorFacts = lowLevel ? resolve.selectors(call.method, encode, context) :
        [{ selector: exact?.selector, via: [] }];
      const receivers = resolve.receivers(call.method, call.head.expression, context);
      const configuration = resolve.configuration(call.method, call.head.expression, context);
      for (const selected of selectorFacts) {
        const receiverFacts = receivers.length ? receivers :
          selected.contract && lowLevel ? [{
            contract: selected.contract, resolution: 'selector_type_hypothesis', via: [],
          }] : [];
        for (const receiver of receiverFacts) {
          for (const choice of entryChoices(project, call, receiver, selected.selector, lowLevel)) {
            if (choice.owner === call.method.owner && receiver.resolution !== 'construction_origin') continue;
            targetDeclarations.push({ ...choice, selector: selected.selector,
              allocation: receiver.allocation,
              via: [...receiver.via, ...selected.via, ...configuration] });
          }
        }
      }
    }
    if (!targetDeclarations.length && !lowLevel)
      targetDeclarations.push(...unresolvedImportChoices(project, call).map((choice) => ({
        ...choice, via: [...choice.via, ...resolve.configuration(call.method, call.head.expression, new Map())],
      })));
    if (!targetDeclarations.length && !lowLevel)
      targetDeclarations.push(...duplicateInterfaceChoices(project, call).map(choice => ({
        ...choice, via: [...choice.via, ...resolve.configuration(call.method, call.head.expression, new Map())],
      })));
    return distinct(targetDeclarations, (choice) =>
      choice.owner.key + '|' + choice.target.key + '|' + choice.resolution + '|' +
      (choice.allocation ? locKey(choice.allocation) : ''));
  }
  function lowLevelCall(call) {
    const head = call.head;
    if (!LOW_LEVEL.has(head.memberName)) return false;
    const type = head.expression?.typeDescriptions?.typeString;
    if (type && !/^address\b/.test(type)) return false;
    if (!type && project.memberClass(call.method, head.expression)) return false;
    return true;
  }
  function report(call, choices, mechanism) {
    byCall.set(call, { choices, mechanism });
    for (const target of distinct(choices.map((choice) => choice.target))) {
      const edge = { ...call, target, kind: 'external' };
      append(outgoing, call.method, edge);
      append(incoming, target, edge);
    }
  }

  // Establish the ordinary typed boundary before looking through its argument bindings.
  const typed = calls.filter((call) => !lowLevelCall(call));
  for (const call of typed) {
    const choices = matches(call, [new Map()], false);
    if (choices.length) report(call, choices, 'typed');
  }
  for (const call of typed) {
    if (byCall.has(call)) continue;
    const choices = matches(call, origins(call.method, incoming), false);
    if (choices.length) report(call, choices, 'typed');
  }
  for (const call of calls.filter(lowLevelCall)) {
    const mechanism = call.head.memberName;
    const choices = ['call', 'staticcall'].includes(mechanism) ?
      matches(call, origins(call.method, incoming), true) : [];
    if (choices.length) report(call, choices, mechanism);
  }

  function addUnresolved(call, reason) {
    const description = call.method.view.location(call.head.expression);
    unresolved.push({
      kind: 'callsite', reason, caller: call.method.owner.node.name, signature: call.method.signature,
      site: call.site, callerEntry: call.method.location, member: call.head.memberName,
      receiverExpression: call.method.view.text.slice(description.start, description.end),
    });
  }
  const routes = new Map();
  const configurationByOwner = new Map();
  for (const call of calls) {
    if (!routes.has(call.method)) routes.set(call.method, callRoutes(call.method, incoming));
    const route = routes.get(call.method);
    if (!route.reachable || !call.method.production || !call.method.view.production(call.node)) continue;
    const info = byCall.get(call);
    if (!info) {
      const head = call.head;
      const base = head.expression?.typeDescriptions?.typeString || '';
      const declared = project.memberClass(call.method, head.expression);
      if (lowLevelCall(call)) {
        if (['delegatecall', 'callcode'].includes(head.memberName)) addUnresolved(call, 'receiver_storage_context');
        else addUnresolved(call, 'selector_or_receiver_unresolved');
      } else if (head.expression?.name !== 'this' && (declared || /^contract /.test(base)))
        addUnresolved(call, 'production_implementation_unresolved');
      continue;
    }
    for (const choice of info.choices) {
      const target = choice.target;
      if (!target.production || !choice.owner.production ||
          info.mechanism === 'staticcall' || ['view', 'pure'].includes(target.node.stateMutability) ||
          target.node.constant) continue;
      const key = choice.owner.key + '|' + target.key;
      if (!configurationByOwner.has(choice.owner))
        configurationByOwner.set(choice.owner, receiverConfiguration(choice.owner, project, assignments));
      if (!candidateMap.has(key)) candidateMap.set(key, {
        receiver: choice.owner.node.name,
        declaration: target.owner.node.name,
        signature: target.signature,
        abiSignature: target.abiSignature,
        selector: target.selector,
        stateMutability: target.node.stateMutability || null,
        entry: target.location,
        receiverDeclaration: choice.owner.location,
        edges: [],
        dependencies: distinct(operationDependencies(target, related(target, outgoing), state,
          configurationByOwner.get(choice.owner)), evidenceKey),
      });
      const candidate = candidateMap.get(key);
      const receiverSite = call.method.view.location(call.head.expression);
      candidate.edges.push({
        caller: call.method.owner.node.name,
        signature: call.method.signature,
        abiSignature: call.method.abiSignature,
        callerEntry: call.method.location,
        site: call.site,
        ancestors: route.ancestors.map((frame) => evidence(frame.method, frame.node, frame.kind)),
        mechanism: info.mechanism,
        resolution: choice.resolution,
        receiverExpression: call.method.view.text.slice(receiverSite.start, receiverSite.end),
        ...(choice.selector && { selector: choice.selector }),
        ...(choice.allocation && { allocation: choice.allocation }),
        dependencies: distinct([...choice.via, ...upstreamDependencies(call, route.ancestors, outgoing)], evidenceKey),
      });
      if (choice.resolution.endsWith('_hypothesis')) addUnresolved(call, 'receiver_binding_unverified');
    }
  }
  const candidates = [...candidateMap.values()].sort((a, b) => byLocation(a.entry, b.entry) ||
    a.receiver.localeCompare(b.receiver));
  for (const candidate of candidates) {
    candidate.edges.sort((a, b) => byLocation(a.site, b.site) || a.resolution.localeCompare(b.resolution));
  }
  return { candidates, unresolved: distinct(unresolved, (item) =>
    JSON.stringify([item.kind, item.path, item.site?.path, item.site?.start, item.reason])) };
}

module.exports = { detect };
