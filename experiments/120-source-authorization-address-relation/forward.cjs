'use strict';

const path = require('node:path').posix;
const { callable, nodes, walk } = require('../73-smt-path-feasibility/ast.cjs');

const METHODS = new Set(['FunctionDefinition', 'ModifierDefinition']);
const SCOPES = new Set(['Block', 'UncheckedBlock', 'ForStatement', 'TryCatchClause']);
const LOCATION_KEY = ({path, start, end}) => JSON.stringify([path, start, end]);
const typeName = (node) => node?.nodeType === 'MemberAccess'
  ? [typeName(node.expression), node.memberName].filter(Boolean).join('.')
  : node?.namePath || node?.pathNode?.name || node?.name;
const addressType = (node) => node?.nodeType === 'ElementaryTypeName' &&
  /^(?:address|address payable)$/.test(node.name);
const constructor = (node) => node?.kind === 'constructor' || node?.isConstructor === true;

function callHead(node) {
  let head = callable(node);
  while (head.nodeType === 'FunctionCall' && head.expression.nodeType === 'MemberAccess' &&
      ['value', 'gas'].includes(head.expression.memberName)) head = head.expression.expression;
  return head;
}

function makeForward(views) {
  const declarations = new Map(), calls = new Map(), changes = new Map();
  const contexts = views.map(view => ({
    view, parents: new Map(),
    contracts: view.tree.nodes.filter(node => node.nodeType === 'ContractDefinition'),
    locals: new Map(),
  }));

  function enclosing(parent, node, predicate) {
    for (let next = parent.get(node); next; next = parent.get(next))
      if (predicate(next)) return next;
    return null;
  }

  for (const context of contexts) {
    const {view, parents, locals} = context;
    for (const node of walk(view.tree)) {
      for (const child of nodes(node)) parents.set(child, node);
      if (['ContractDefinition', 'StructDefinition', 'VariableDeclaration'].includes(node.nodeType))
        declarations.set(LOCATION_KEY(view.location(node)), {context, node});
      if (node.nodeType === 'FunctionCall')
        calls.set(LOCATION_KEY(view.location(node)), {context, node});
      if (METHODS.has(node.nodeType)) locals.set(node, []);
      if (node.nodeType === 'VariableDeclaration' && node.name) {
        const method = enclosing(parents, node, n => METHODS.has(n.nodeType));
        if (method) locals.get(method).push(node);
      }
    }
  }

  const location = ({context, node}) => context.view.location(node);

  function reference(context, node) {
    const known = context.view.references.get(node?.referencedDeclaration ??
      node?.pathNode?.referencedDeclaration);
    return known ? declarations.get(LOCATION_KEY(known)) : null;
  }

  function imported(context, name) {
    if (!name) return [];
    return context.view.tree.nodes.filter(node => node.nodeType === 'ImportDirective').flatMap(node => {
      const file = node.file;
      const unit = file.startsWith('.') ? path.join(path.dirname(context.view.name), file) : path.normalize(file);
      const units = contexts.filter(other => other.view.name === unit);
      const source = units.length === 1 ? units[0] : null;
      if (node.unitAlias) {
        const [namespace, member, ...rest] = name.split('.');
        return namespace === node.unitAlias && member && !rest.length ? [{source, name: member}] : [];
      }
      if (node.symbolAliases?.length)
        return node.symbolAliases.filter(({foreign, local}) => (local || typeName(foreign)) === name)
          .map(({foreign}) => ({source, name: typeName(foreign)}));
      if (source?.contracts.some(contract => contract.name === name) ||
          (!source && path.basename(file) === name + '.sol')) return [{source, name}];
      return [];
    });
  }

  function contractType(context, node) {
    if (!node) return null;
    if (context.view.mode === 'typed') {
      const record = reference(context, node);
      return record?.node.nodeType === 'ContractDefinition' ? record : null;
    }
    const name = typeName(node);
    const possibilities = [{source: context, name}, ...imported(context, name)];
    const hits = possibilities.flatMap(option => (option.source?.contracts || [])
      .filter(candidate => candidate.name === option.name)
      .map(candidate => ({context: option.source, node: candidate})));
    const unique = [...new Map(hits.map(hit => [hit.node, hit])).values()];
    return unique.length === 1 ? unique[0] : null;
  }

  function hierarchy(record, seen = new Set()) {
    if (!record || seen.has(record.node)) return [];
    seen.add(record.node);
    const parents = record.node.baseContracts.map(base => contractType(record.context, base.baseName));
    return [record, ...parents.flatMap(base => hierarchy(base, seen))];
  }

  function variable(context, owner, method, node) {
    if (node?.nodeType !== 'Identifier') return null;
    if (context.view.mode === 'typed') {
      const record = reference(context, node);
      return record?.node.nodeType === 'VariableDeclaration' ? record : null;
    }
    // Use the lexical scope and import/inheritance declarations in an untyped tree.
    // Treat every same-named visible lexical declaration as a possible shadow.
    const use = context.view.location(node).start;
    const legacyScope = /^0\.[0-4]\./.test(context.view.version || '');
    const local = (context.locals.get(method) || []).find(declaration => {
      if (declaration.name !== node.name) return false;
      if (legacyScope) return true;
      if (context.view.location(declaration).start > use) return false;
      const block = enclosing(context.parents, declaration, n => SCOPES.has(n.nodeType) || n === method);
      const scope = context.view.location(block);
      return scope.start <= use && use < scope.end;
    });
    if (local) return {context, node: local};
    const fields = hierarchy({context, node: owner}).flatMap(base => base.node.nodes
      .filter(field => field.nodeType === 'VariableDeclaration' && field.name === node.name &&
        (base.node === owner || field.visibility !== 'private'))
      .map(field => ({context: base.context, node: field})));
    return fields.length === 1 ? fields[0] : null;
  }

  function stateOrigin(context, owner, method, node) {
    if (!node) return null;
    if (node.nodeType === 'TupleExpression' && node.components.length === 1)
      return stateOrigin(context, owner, method, node.components[0]);
    if (node.nodeType === 'Identifier') {
      const declaration = variable(context, owner, method, node);
      if (!declaration || declaration.context.parents.get(declaration.node)?.nodeType !== 'ContractDefinition' ||
          declaration.node.storageLocation === 'transient') return null;
      return {declaration, parts: [], type: declaration.node.typeName, typeContext: declaration.context};
    }
    if (node.nodeType === 'IndexAccess') {
      const base = stateOrigin(context, owner, method, node.baseExpression);
      const type = base?.type?.valueType || base?.type?.baseType;
      return type ? {...base, parts: [...base.parts, null], type} : null;
    }
    if (node.nodeType === 'MemberAccess') {
      const base = stateOrigin(context, owner, method, node.expression);
      const member = reference(context, node);
      if (!base || member?.node.nodeType !== 'VariableDeclaration' ||
          member.context.parents.get(member.node)?.nodeType !== 'StructDefinition') return null;
      return {...base, parts: [...base.parts, member.node.name], type: member.node.typeName,
        typeContext: member.context};
    }
    return null;
  }

  function cast(context, owner, method, expression, permitImport) {
    if (expression?.nodeType !== 'FunctionCall' || expression.arguments.length !== 1 ||
        (context.view.mode === 'typed' && expression.kind !== 'typeConversion')) return null;
    const head = callable(expression);
    if (head.nodeType === 'ElementaryTypeNameExpression')
      return addressType(head.typeName) || ['address', 'payable'].includes(head.typeName) ?
        expression.arguments[0] : null;
    if (head.nodeType === 'Identifier' && head.name === 'payable') return expression.arguments[0];
    if (context.view.mode === 'syntax' && (variable(context, owner, method, head) ||
        hierarchy({context, node: owner}).some(base => base.node.nodes.some(node =>
          METHODS.has(node.nodeType) && node.name === typeName(head))))) return null;
    const importMatches = permitImport && imported(context, typeName(head)).length === 1;
    return contractType(context, head) || importMatches ? expression.arguments[0] : null;
  }

  function unwrapped(context, owner, method, expression, permitImport = false) {
    let node = expression;
    while (node?.nodeType === 'FunctionCall') {
      const next = cast(context, owner, method, node, permitImport);
      if (!next) break;
      node = next;
      permitImport = false;
    }
    return node;
  }

  function recordChange(context, owner, method, left, right, node) {
    if (left.nodeType === 'TupleExpression') {
      for (const part of left.components.filter(Boolean))
        recordChange(context, owner, method, part, null, node);
      return;
    }
    const origin = stateOrigin(context, owner, method, left);
    if (!origin) return;
    const key = LOCATION_KEY(location(origin.declaration));
    if (!changes.has(key)) changes.set(key, []);
    changes.get(key).push({context, owner, method, node, right, parts: origin.parts, site: context.view.location(node)});
  }

  for (const context of contexts) {
    for (const owner of context.contracts) {
      for (const method of owner.nodes.filter(node => METHODS.has(node.nodeType))) {
        for (const node of walk(method.body)) {
          if (node.nodeType === 'Assignment')
            recordChange(context, owner, method, node.leftHandSide, node.operator === '=' ? node.rightHandSide : null, node);
          if (node.nodeType === 'UnaryOperation' && ['delete', '++', '--'].includes(node.operator))
            recordChange(context, owner, method, node.subExpression, null, node);
        }
      }
    }
  }

  function creation(binding) {
    const {context, owner, method, right} = binding;
    const expression = unwrapped(context, owner, method, right);
    const head = expression?.nodeType === 'FunctionCall' && callable(expression);
    if (head?.nodeType !== 'NewExpression') return null;
    const target = contractType(context, head.typeName);
    return target && {target, site: context.view.location(expression)};
  }

  return function classify(candidate, edge) {
    const call = calls.get(LOCATION_KEY(edge.site));
    const target = declarations.get(LOCATION_KEY(candidate.receiverDeclaration));
    if (!call || target?.node.nodeType !== 'ContractDefinition' || target.node.name !== candidate.receiver)
      return null;
    const {context, node} = call;
    const method = enclosing(context.parents, node, n => METHODS.has(n.nodeType));
    const owner = enclosing(context.parents, node, n => n.nodeType === 'ContractDefinition');
    const head = callHead(node);
    if (!method || owner?.name !== edge.caller || head.nodeType !== 'MemberAccess' ||
        LOCATION_KEY(context.view.location(method)) !== LOCATION_KEY(edge.callerEntry)) return null;
    const actual = head.expression;
    const receiver = unwrapped(context, owner, method, actual, edge.resolution === 'imported_interface_hypothesis');
    const origin = stateOrigin(context, owner, method, receiver);
    if (!origin) return null;
    const declaredType = contractType(origin.typeContext, origin.type);
    const declaration = location(origin.declaration);
    const evidence = {declaration, expression: context.view.location(actual)};
    const indexed = origin.parts.includes(null);
    const unresolvedType = !declaredType && !addressType(origin.type);
    if (unresolvedType && (origin.typeContext.view.mode !== 'syntax' ||
        origin.type?.nodeType !== 'UserDefinedTypeName' ||
        !edge.dependencies?.some(item => item.kind === 'receiver_declaration' &&
          LOCATION_KEY(item.entry) === LOCATION_KEY(declaration)))) return null;
    const writes = (changes.get(LOCATION_KEY(declaration)) || []).filter(write =>
      write.parts.every((part, index) => index >= origin.parts.length || part === null ||
        origin.parts[index] === null || part === origin.parts[index]));
    const inCall = writes.some(write => write.method === method && write.site.start < edge.site.end);
    if (!origin.parts.length) {
      const initializer = origin.declaration.node.value && {
        ...origin.declaration, right: origin.declaration.node.value,
        owner: origin.declaration.context.parents.get(origin.declaration.node),
      };
      const binding = initializer ? (!writes.length && initializer) :
        (writes.length === 1 && constructor(writes[0].method) && writes[0]);
      if (binding && (binding.method !== method || binding.site.start < edge.site.start)) {
        const allocated = creation(binding);
        if (allocated && LOCATION_KEY(location(allocated.target)) === LOCATION_KEY(location(target)))
          return {kind: 'state_construction', strength: 'bound', ...evidence, creation: allocated.site};
      }
    }
    if (inCall) return null;
    if (indexed) return {kind: 'indexed_state_address', strength: 'clue', ...evidence};
    if (unresolvedType) return {kind: 'unresolved_state_type', strength: 'clue', ...evidence};
    if (declaredType) {
      const typeDeclaration = location(declaredType);
      const sameType = record => LOCATION_KEY(location(record)) === LOCATION_KEY(typeDeclaration);
      if (sameType(target))
        return {kind: 'exact_state_type', strength: 'bound', ...evidence, typeDeclaration};
      if ((declaredType.node.contractKind === 'interface' || declaredType.node.abstract ||
           declaredType.node.fullyImplemented === false) && hierarchy(target).slice(1).some(sameType))
        return {kind: 'matching_state_interface', strength: 'bound', ...evidence, typeDeclaration};
      if (edge.resolution === 'compatible_interface')
        return {kind: 'compatible_state_interface', strength: 'clue', ...evidence, typeDeclaration};
    }
    return {kind: receiver === actual ? 'persistent_address' : 'cast_state_address', strength: 'clue', ...evidence};
  };
}

module.exports = {makeForward};
