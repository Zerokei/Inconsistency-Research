'use strict';

// Index declarations and reads in supplied source units, never in deployment artifacts.
const fs = require('node:fs');
const {compile} = require('./compiler.cjs');
const {pairViews} = require('./rules/116-source-ast.cjs');
const {walk, callable} = require('./rules/73-ast.cjs');
const {declarations, publicFunctions, locationKey, selector} = require('./runtime-scope.cjs');

function abiType(type) {
  if (/^(address( payable)?|contract [\w.$]+)$/.test(type)) return 'address';
  if (/^(u?int(\d+)|bytes(\d+)?|bool|string)$/.test(type)) return type;
  return null;
}

function member(node) {
  if (node.nodeType === 'FunctionDefinition') {
    if (!['public', 'external'].includes(node.visibility)) return null;
    const returns = node.returnParameters.parameters;
    if (!['pure', 'view'].includes(node.stateMutability) || returns.length !== 1 ||
        abiType(returns[0].typeDescriptions.typeString) !== 'address') return null;
    const args = node.parameters.parameters.map(p => abiType(p.typeDescriptions.typeString));
    return args.includes(null) ? null : {signature: node.name+'('+args.join(',')+')', args};
  }
  if (node.nodeType !== 'VariableDeclaration' || node.visibility !== 'public') return null;
  const args = [];
  let type = node.typeName;
  while (type?.nodeType === 'Mapping') {
    args.push(abiType(type.keyType.typeDescriptions.typeString));
    type = type.valueType;
  }
  if (!type || args.includes(null) || abiType(type.typeDescriptions.typeString) !== 'address') return null;
  return {signature: node.name+'('+args.join(',')+')', args};
}

function field(node) {
  if (!node.stateVariable || node.constant || node.storageLocation === 'transient' ||
      abiType(node.typeDescriptions.typeString) !== 'address') return null;
  return {kind: node.mutability === 'immutable' ? 'immutable' : 'storage', member: node.name};
}

function literal(node) {
  if (node.nodeType === 'Literal') {
    if (node.subdenomination) return null;
    if (node.kind === 'bool') return node.value === 'true';
    if (['number','string','unicodeString'].includes(node.kind)) return node.value;
    if (node.kind === 'hexString') return '0x'+node.hexValue;
  }
  // An explicit address literal is common in deployment-independent lookups.
  if (node.kind === 'typeConversion' && abiType(node.typeDescriptions.typeString) === 'address' &&
      node.arguments.length === 1 && node.arguments[0].kind === 'number') {
    const val = node.arguments[0].value;
    if (/^(?:0x[0-9a-fA-F]+|[0-9]+)$/.test(val) && !node.arguments[0].subdenomination) {
      const n = BigInt(val);
      if (n < 2n**160n) return '0x'+n.toString(16).padStart(40,'0');
    }
  }
  return null;
}

function* expressions(node) {
  for (const modifier of node.modifiers || []) {
    for (const argument of modifier.arguments || []) yield* walk(argument);
  }
  yield* walk(node.body);
}

function functionReads(entry, index, owners, shadowed) {
  const visited = new Set(), reads = new Map(), lookups = new Map();
  function collect({view, node}) {
    const key = locationKey(view.location(node));
    if (visited.has(key)) return;
    visited.add(key);
    function local(id) {
      const resolved = index.ref(view, id);
      return resolved && owners.has(resolved.owner?.node) ? resolved : null;
    }
    for (const modifier of node.modifiers || []) {
      const declaration = local(modifier.modifierName.referencedDeclaration);
      if (declaration && !declaration.node.virtual && !shadowed.has(declaration.node)) collect(declaration);
    }
    const writeOnly = new Set();
    for (const n of expressions(node)) {
      if (n.nodeType === 'Assignment' && n.operator === '=') writeOnly.add(n.leftHandSide);
      if (n.nodeType === 'UnaryOperation' && n.operator === 'delete') writeOnly.add(n.subExpression);
      if (n.nodeType === 'Identifier' && !writeOnly.has(n)) {
        const decl = local(n.referencedDeclaration);
        const f = decl && field(decl.node);
        if (f) reads.set(JSON.stringify(f), f);
      }
      if (n.nodeType !== 'FunctionCall') continue;
      const expr = callable(n);
      if (expr.nodeType === 'Identifier' && n.kind === 'functionCall') {
        const next = local(expr.referencedDeclaration);
        if (next?.node.nodeType === 'FunctionDefinition' && !next.node.virtual && !shadowed.has(next.node)) collect(next);
      }
      if (expr.nodeType !== 'MemberAccess') continue;
      let receiver = expr.expression;
      if (receiver.kind === 'typeConversion' && receiver.arguments.length === 1) receiver = receiver.arguments[0];
      if (receiver.nodeType !== 'Identifier') continue;
      const decl = local(receiver.referencedDeclaration);
      const via = decl && field(decl.node);
      const called = index.ref(view, expr.referencedDeclaration);
      const method = called && member(called.node);
      if (via && method) {
        let args = n.arguments.map(literal);
        if (n.names?.length) {
          const params = called.node.parameters?.parameters || [];
          args = params.length === args.length ? params.map(p => args[n.names.indexOf(p.name)] ?? null) : args.map(() => null);
        }
        const call = {via, member: method.signature, args};
        lookups.set(JSON.stringify(call), call);
      }
    }
  }
  collect(entry);
  return {fields: [...reads.values()], lookups: [...lookups.values()]};
}

function main(input) {
  const solc = require(input.compiler || 'solc');
  const compiled = compile(input.sources, input.settings, solc);
  const versions = [solc,...(input.fallback || [])];
  const views = compiled.errors ? pairViews(input.sources, versions, input.settings).views : compiled.views;
  const index = declarations(views), hosts = [];
  for (const host of index.owners) {
    if (!input.names.includes(host.node.name) || host.node.abstract || host.node.fullyImplemented === false ||
        !['contract','library'].includes(host.node.contractKind)) continue;
    const chain = index.lineage(host);
    if (!chain.length) continue;
    const fields = [], methods = new Map(), bodies = new Map(), shadowed = new Set();
    for (const {view,node} of chain) {
      for (const n of node.nodes) {
        const where = {source: view.path, contract: node.name};
        // Old compilers allow implicit virtual dispatch. A shared body is
        // followed only when the declaration is unambiguous for this host.
        if (['ModifierDefinition','FunctionDefinition'].includes(n.nodeType)) {
          const key = n.nodeType+':'+(n.nodeType === 'ModifierDefinition' ? n.name : selector(n));
          if (bodies.has(key)) {
            shadowed.add(bodies.get(key));
            shadowed.add(n);
          }
          bodies.set(key,n);
        }
        const f = field(n);
        if (f) fields.push({...f, ...where});
        const m = member(n);
        if (m && !methods.has(m.signature)) methods.set(m.signature,{...m,...where});
      }
    }
    const owners = new Set(chain.map(c => c.node));
    const entries = publicFunctions(chain).map(e => ({
      source:e.view.path, line:e.view.location(e.node).startLine, name:e.node.name || e.node.kind,
      ...functionReads(e,index,owners,shadowed),
    }));
    hosts.push({source:host.view.path, contract:host.node.name, fields, methods:[...methods.values()], entries});
  }
  return hosts;
}
process.stdout.write(JSON.stringify(main(JSON.parse(fs.readFileSync(0,'utf8')))));
