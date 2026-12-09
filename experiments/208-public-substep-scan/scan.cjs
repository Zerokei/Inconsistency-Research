'use strict';

// Scan declaration-local reachability. Parsing and source/section mapping use the
// same offline frontend as the other detectors, with one case per import scope.
const fs = require('node:fs');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {walk, callable, span, sha} = require('../73-smt-path-feasibility/ast.cjs');

function isMutableEntry(fn, owner) {
  return fn.nodeType === 'FunctionDefinition' && ['external', 'public'].includes(fn.visibility)
    && !fn.isConstructor && fn.kind !== 'constructor'
    && !(fn.kind == null && fn.name === owner)
    && !fn.constant && !['pure', 'view'].includes(fn.stateMutability);
}

function localCall(node) {
  if (node.nodeType === 'ModifierInvocation')
    return {target:node.modifierName, kind:'ModifierDefinition', args:node.arguments || []};
  if (node.nodeType !== 'FunctionCall') return null;
  const target = callable(node);
  if (target.nodeType !== 'Identifier' &&
      !(target.nodeType === 'MemberAccess' && target.expression.name === 'this')) return null;
  return {target, kind:'FunctionDefinition', args:node.arguments};
}

function candidateEdges(nodes, typed) {
  const edges = new Map();
  for (const fn of nodes) {
    const children = new Set();
    for (const root of [fn.body, ...(fn.modifiers || [])]) {
      for (const node of walk(root)) {
        const call = localCall(node);
        if (!call) continue;
        if (typed) {
          children.add(call.target.referencedDeclaration);
        } else {
          // A syntax-only name/arity match may be shadowed or overloaded.
          // Keep these paths exclusively in the unresolved review list.
          const name = call.target.memberName || call.target.name || call.target.namePath;
          for (const other of nodes)
            if (other.name === name && other.nodeType === call.kind &&
                other.parameters.parameters.length === call.args.length) children.add(other.id);
        }
      }
    }
    edges.set(fn.id, children);
  }
  return edges;
}

function scanContract(view, contract) {
  const definitions = contract.nodes.filter(n =>
    ['FunctionDefinition','ModifierDefinition'].includes(n.nodeType) && n.body);
  const entries = definitions.filter(n => isMutableEntry(n, contract.name));
  const edges = candidateEdges(definitions, view.mode === 'typed');
  const parents = new Map();
  const entryIds = new Set(entries.map(n => n.id));
  for (const parent of entries) {
    const pending = [...edges.get(parent.id)];
    const seen = new Set([parent.id]);
    while (pending.length) {
      const id = pending.pop();
      if (!edges.has(id) || seen.has(id)) continue;
      seen.add(id);
      if (entryIds.has(id)) {
        if (!parents.has(id)) parents.set(id, []);
        parents.get(id).push({name:parent.name, line:view.location(parent).startLine, src:parent.src.split(':').slice(0,2).join(':')});
      }
      for (const child of edges.get(id)) pending.push(child);
    }
  }
  const candidates = [];
  for (const fn of entries) {
    if (!parents.has(fn.id)) continue;
    const [start,end] = span(fn);
    candidates.push({name:fn.name, line:view.location(fn).startLine, body_sha256:sha(view.raw.subarray(start,end)),
      parents:parents.get(fn.id)});
  }
  return {name:contract.name, line:view.location(contract).startLine, mutable_entries:entries.length, candidates};
}

function scanCase(spec) {
  const sources = loadSources(spec);
  const {views, unresolved} = parseSources(sources);
  const units = views.map(view => {
    const contracts = [], dependency_only = [];
    for (const node of view.tree.nodes) {
      if (node.nodeType !== 'ContractDefinition' || node.contractKind !== 'contract') continue;
      if (view.production(node)) contracts.push(scanContract(view, node));
      else dependency_only.push(node.name);
    }
    return {path:view.path, sha256:sha(view.raw), mode:view.mode, contracts, dependency_only};
  });
  return {case_id:spec.case_id, project:spec.project, units, unresolved};
}

if (require.main === module) {
  const cases = JSON.parse(fs.readFileSync(0,'utf8'));
  process.stdout.write(JSON.stringify(cases.map(scanCase)));
}
module.exports = {scanContract, scanCase};
