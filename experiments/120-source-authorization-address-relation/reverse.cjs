'use strict';

const { callable, walk } = require('../73-smt-path-feasibility/ast.cjs');

const ROUTINES = new Set(['FunctionDefinition', 'ModifierDefinition']);
const GENERIC = new Set([
  'abstract', 'account', 'adapter', 'address', 'admin', 'aggregator', 'asset', 'authority', 'base', 'bridge',
  'caller', 'config', 'configuration', 'contract', 'controller', 'core', 'delegate', 'destination', 'distributor', 'endpoint',
  'engine', 'exchange', 'executor', 'factory', 'gateway', 'governance', 'guardian', 'handler',
  'helper', 'i', 'implementation', 'interface', 'manager', 'market', 'module', 'operator', 'oracle', 'owner',
  'payment', 'pool', 'position', 'processor', 'protocol', 'proxy', 'receiver', 'registry',
  'relay', 'relayer', 'router', 'sender', 'service', 'source', 'staking', 'strategy',
  'target', 'token', 'treasury', 'upstream', 'validator', 'vault', 'wallet', 'wrapper',
]);

const key = (site) => JSON.stringify([site.path, site.start, site.end]);
const isConstructor = (node) => node.kind === 'constructor' || node.isConstructor === true;
// Solc sets stateVariable only after semantic analysis. These declarations are immediate contract children.
const fieldDeclaration = (node) => node.nodeType === 'VariableDeclaration';
const concrete = ({ node }) => node.contractKind === 'contract' &&
  node.abstract !== true && node.fullyImplemented !== false;
const addressType = (node) => node?.nodeType === 'ElementaryTypeName' && /^address\b/.test(node.name);
const reference = (node) => node?.referencedDeclaration ?? node?.pathNode?.referencedDeclaration;
const syntaxName = (node) => node?.name || node?.namePath || node?.pathNode?.name;

function componentName(name) {
  const words = name.replace(/([A-Z])([A-Z][a-z])/g, '$1_$2')
    .replace(/([a-z0-9])([A-Z])/g, '$1_$2').toLowerCase().split('_').filter(Boolean);
  return words.join('').length >= 4 && words.some((word) => !GENERIC.has(word) && !/^v?\d+$/.test(word))
    ? words.join('_') : null;
}

function unwrapAddress(node) {
  while (node?.nodeType === 'FunctionCall' && node.arguments?.length === 1) {
    const head = callable(node);
    if (head.nodeType !== 'ElementaryTypeNameExpression' ||
        !(addressType(head.typeName) || head.typeName === 'address' || head.typeName === 'payable')) break;
    node = node.arguments[0];
  }
  return node;
}

function emptyAddress(project, view, node) {
  let literal = unwrapAddress(node);
  if (literal?.nodeType === 'FunctionCall' && literal.arguments?.length === 1 &&
      project.contract(view, callable(literal))) literal = unwrapAddress(literal.arguments[0]);
  return literal?.nodeType === 'Literal' && /^(?:0+|0x0+)$/i.test(literal.value);
}

function index(views) {
  const records = new Map();
  const contracts = [];
  const localContracts = new Map();
  function record(view, node, owner) {
    const site = view.location(node);
    const entry = { view, node, owner, site };
    const id = key(site);
    records.set(id, records.has(id) ? null : entry);
    return entry;
  }
  for (const view of views) {
    const names = new Map();
    localContracts.set(view, names);
    for (const node of view.tree.nodes) {
      if (node.nodeType !== 'ContractDefinition') continue;
      const owner = record(view, node);
      contracts.push(owner);
      names.set(node.name, names.has(node.name) ? null : owner);
      owner.children = node.nodes.filter((child) => fieldDeclaration(child) || ROUTINES.has(child.nodeType))
        .map((child) => record(view, child, owner));
      for (const method of owner.children.filter(({ node: child }) => ROUTINES.has(child.nodeType))) {
        for (const child of method.node.parameters?.parameters || []) record(view, child, owner);
      }
    }
  }
  function resolve(view, node) {
    const site = view.references.get(reference(node));
    return site && records.get(key(site));
  }
  function contract(view, node) {
    const resolved = resolve(view, node);
    if (resolved?.node.nodeType === 'ContractDefinition') return resolved;
    if (view.mode === 'syntax') return localContracts.get(view).get(syntaxName(node));
    return null;
  }
  function hierarchy(owner) {
    if (owner.bases) return owner.bases;
    if (owner.view.mode === 'typed') {
      owner.bases = [owner, ...(owner.node.linearizedBaseContracts || []).slice(1).map((id) =>
        resolve(owner.view, { referencedDeclaration: id })).filter(Boolean)];
      return owner.bases;
    }
    const bases = new Set([owner]);
    function visit(current) {
      for (const { baseName } of current.node.baseContracts) {
        const parent = contract(current.view, baseName);
        if (!parent || bases.has(parent)) continue;
        bases.add(parent);
        visit(parent);
      }
    }
    visit(owner);
    owner.bases = [...bases];
    return owner.bases;
  }
  return { at: (site) => site && records.get(key(site)), contracts, resolve, contract, hierarchy };
}

function configurationFields(project, receiver) {
  const owners = project.hierarchy(receiver);
  const fields = new Map();
  for (const owner of owners) {
    for (const field of owner.children.filter(({ node }) => fieldDeclaration(node))) {
      const type = project.contract(field.view, field.node.typeName);
      if (!type && !addressType(field.node.typeName)) continue;
      const initial = field.node.value;
      const writes = initial && !emptyAddress(project, field.view, initial) ?
        [{ field, expression: initial, site: field.site }] : [];
      fields.set(field, { field, type, writes });
    }
  }
  if (!fields.size) return [];
  for (const owner of owners) {
    const byName = new Map();
    if (owner.view.mode === 'syntax') {
      for (const base of project.hierarchy(owner)) for (const member of base.children) {
        if (!fieldDeclaration(member.node)) continue;
        const name = member.node.name;
        byName.set(name, byName.has(name) ? null : member);
      }
    }
    for (const method of owner.children.filter(({ node }) => node.body)) {
      const nodes = [...walk(method.node)];
      const localNames = method.view.mode === 'syntax' ? new Set(nodes
        .filter((node) => node.nodeType === 'VariableDeclaration').map((node) => node.name)) : null;
      for (const node of nodes) {
        const left = node.leftHandSide;
        if (node.nodeType !== 'Assignment' || node.operator !== '=' || left?.nodeType !== 'Identifier') continue;
        const field = method.view.mode === 'typed' ? project.resolve(method.view, left) :
          !localNames.has(left.name) && byName.get(left.name);
        const configured = fields.get(field);
        if (configured && !emptyAddress(project, method.view, node.rightHandSide))
          configured.writes.push({ method, field, expression: node.rightHandSide, site: method.view.location(node) });
      }
    }
  }
  return [...fields.values()].filter(({ writes }) => writes.length);
}

function allocation(project, view, expression) {
  if (expression?.nodeType !== 'FunctionCall') return null;
  const head = callable(expression);
  return head.nodeType === 'NewExpression' ? project.contract(view, head.typeName) : null;
}

function writerType(project, write) {
  const expression = unwrapAddress(write.expression);
  const view = write.method?.view || write.field.view;
  const allocated = allocation(project, view, expression);
  if (allocated) return allocated;
  if (expression?.nodeType !== 'Identifier') return null;
  const parameters = write.method?.node.parameters?.parameters || [];
  if (view.mode === 'typed') {
    const declared = project.resolve(view, expression);
    return parameters.includes(declared?.node) ? project.contract(view, declared.node.typeName) : null;
  }
  // The unresolved AST cannot distinguish parameter references from shadowing.
  return null;
}

function deploymentWrites(project, upstream, receiver) {
  const createdWith = [];
  for (const method of upstream.children) {
    if (!method.node.body || !method.view.production(method.node)) continue;
    for (const node of walk(method.node.body)) {
      if (allocation(project, method.view, node) === receiver) createdWith.push({ method, node });
    }
  }
  return ({ method, expression }) => {
    if (method?.owner !== receiver || !isConstructor(method.node) || !createdWith.length) return null;
    const source = unwrapAddress(expression);
    if (source?.nodeType === 'MemberAccess' && source.memberName === 'sender' &&
        source.expression?.nodeType === 'Identifier' && source.expression.name === 'msg')
      return createdWith[0];
    if (method.view.mode !== 'typed' || source?.nodeType !== 'Identifier') return null;
    const position = method.node.parameters.parameters.indexOf(project.resolve(method.view, source)?.node);
    if (position < 0) return null;
    return createdWith.find(({ node }) => {
      if (node.names?.length) return false;
      const arg = unwrapAddress(node.arguments[position]);
      return arg?.nodeType === 'Identifier' && arg.name === 'this';
    });
  };
}

function makeReverse(views) {
  const project = index(views);
  const configured = new Map();
  const pairs = new Map();
  const componentOwners = new Map();
  for (const owner of project.contracts.filter(concrete)) {
    const names = new Map();
    for (const base of project.hierarchy(owner)) {
      const name = componentName(base.node.name);
      if (name && !names.has(name)) names.set(name, { owner, site: base.site, unresolved: false });
    }
    if (owner.view.mode === 'syntax') for (const { baseName } of owner.node.baseContracts) {
      const written = syntaxName(baseName);
      // A written, unqualified base name survives an unresolved import as a naming clue.
      if (!written || written.includes('.') || project.contract(owner.view, baseName)) continue;
      const name = componentName(written);
      if (name && !names.has(name)) names.set(name, { owner, site: owner.view.location(baseName), unresolved: true });
    }
    for (const [name, component] of names)
      componentOwners.set(name, componentOwners.has(name) ? null : component);
  }
  function evidence(receiver, upstream) {
    if (!configured.has(receiver)) configured.set(receiver, configurationFields(project, receiver));
    if (!configured.get(receiver).length) return null;
    const deployments = deploymentWrites(project, upstream, receiver);
    const components = project.hierarchy(upstream);
    let hint = null;
    for (const { field, type, writes } of configured.get(receiver)) {
      for (const write of writes) {
        const deployed = deployments(write);
        if (deployed) return { kind: 'concrete_write', confirmed: true, field: field.site,
          write: write.site, deployment: deployed.method.view.location(deployed.node) };
        if (writerType(project, write) === upstream)
          return { kind: 'concrete_write', confirmed: true, field: field.site, write: write.site };
      }
      if (type === upstream)
        return { kind: 'concrete_type', confirmed: true, field: field.site };
      const matched = components.find((component) => component === type &&
        componentOwners.get(componentName(component.node.name))?.owner === upstream);
      if (matched && hint?.kind !== 'declared_interface' && hint?.kind !== 'declared_base') {
        hint = { kind: matched.node.contractKind === 'interface' ? 'declared_interface' : 'declared_base',
          confirmed: false, field: field.site };
      }
      const role = componentOwners.get(componentName(field.node.name));
      if (!hint && !(type && concrete(type)) && role?.owner === upstream)
        hint = { kind: 'component_name', confirmed: false, field: field.site,
          component: role.site, unresolvedBase: role.unresolved };
    }
    return hint;
  }
  return (candidate, edge) => {
    const receiver = project.at(candidate.receiverDeclaration);
    const caller = project.at(edge.callerEntry);
    const upstream = caller?.owner;
    if (receiver?.node.nodeType !== 'ContractDefinition' || receiver.node.name !== candidate.receiver ||
        !upstream || upstream.node.name !== edge.caller || !concrete(upstream) || upstream === receiver) return null;
    const pair = JSON.stringify([key(receiver.site), key(upstream.site)]);
    if (!pairs.has(pair)) pairs.set(pair, evidence(receiver, upstream));
    return pairs.get(pair);
  };
}

module.exports = { makeReverse };
