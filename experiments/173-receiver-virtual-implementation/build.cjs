'use strict';

const {walk} = require('../73-smt-path-feasibility/ast.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {sourceAliases} = require('../116-cross-contract-source-authorization/task-builder.cjs');
const {build: buildQueue} = require('../134-receiver-decider-apply/build.cjs');

function identity(span) {
  return span && JSON.stringify([span.path, span.start, span.end]);
}

function catalog(sources) {
  const aliases = new Map(Object.entries(sourceAliases(sources)).map(([alias, path]) => [path, alias]));
  const contracts = new Map(), functions = new Map(), calls = [];
  for (const view of parseSources(sources).views) {
    if (view.mode !== 'typed') continue;
    // Compiler IDs belong to this compilation. Source spans identify declarations across views.
    const reference = id => identity(view.references.get(id));
    for (const node of view.tree.nodes.filter(n => n.nodeType === 'ContractDefinition')) {
      const span = view.location(node), key = identity(span);
      const contract = {node, span, view, alias: aliases.get(view.path), functions: [],
        bases: (node.linearizedBaseContracts || []).map(reference)};
      contracts.set(key, contract);
      for (const fn of node.nodes.filter(n => n.nodeType === 'FunctionDefinition')) {
        const loc = view.location(fn), id = identity(loc);
        functions.set(id, {fn, loc, owner: key, bases: (fn.baseFunctions || []).map(reference)});
        contract.functions.push(id);
        if (!fn.body) continue;
        for (const call of walk(fn.body)) {
          if (call.nodeType !== 'FunctionCall' || call.expression?.nodeType !== 'Identifier') continue;
          calls.push({loc: view.location(call), alias: contract.alias, target: reference(call.expression.referencedDeclaration)});
        }
      }
    }
  }
  return {contracts, functions, calls};
}

function excerpt(contract, span, role, header = false) {
  const {view, alias} = contract;
  let source = view.text.slice(span.start, span.end);
  if (header) {
    // Ignore braces in Solidity comments and the arguments of a base constructor.
    const tokens = source.matchAll(/\/\*[\s\S]*?\*\/|\/\/[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[(){}]/g);
    let depth = 0;
    for (const {0: token, index} of tokens) {
      if (token === '(') depth++;
      if (token === ')') depth--;
      if (token === '{' && depth === 0) { source = source.slice(0, index + 1); break; }
    }
  }
  return {path: alias, start: span.start, end: span.start + source.length, startLine: span.startLine,
    endLine: span.startLine + source.split('\n').length - 1, source, roles: [role]};
}

function candidates(index, target) {
  const base = index.functions.get(target);
  if (!base || base.fn.body || !['internal', 'public'].includes(base.fn.visibility)) return [];
  // Include all compiler-declared overrides, including through abstract intermediate classes.
  const overrides = new Set([target]);
  for (let previous = 0; previous !== overrides.size;) {
    previous = overrides.size;
    for (const [key, item] of index.functions) {
      if (item.bases.some(parent => overrides.has(parent))) overrides.add(key);
    }
  }
  const items = new Map();
  function add(piece) { items.set(identity(piece), piece); }
  for (const contract of index.contracts.values()) {
    if (contract.node.contractKind !== 'contract' || contract.node.abstract || contract.node.fullyImplemented === false ||
        !contract.bases.includes(base.owner)) continue;
    // Solidity linearization lists the most derived class first.
    const resolved = contract.bases.flatMap(key => index.contracts.get(key)?.functions || [])
      .find(key => overrides.has(key));
    const item = index.functions.get(resolved);
    if (!item?.fn.body) continue;
    add(excerpt(index.contracts.get(base.owner), base.loc, 'abstract_internal_declaration'));
    for (const key of contract.bases) {
      const ancestor = index.contracts.get(key);
      if (ancestor?.bases.includes(base.owner)) add(excerpt(ancestor, ancestor.span, 'candidate_dispatch_contract', true));
    }
    add(excerpt(index.contracts.get(item.owner), item.loc, 'candidate_virtual_implementation'));
  }
  return [...items.values()];
}

function enrich(packets, sources) {
  if (!packets.length) return [];
  const index = catalog(sources), cache = new Map();
  return packets.map(packet => {
    const anchors = packet.evidence.filter(piece => !piece.id.startsWith('virtual-'));
    const targets = new Set(index.calls.filter(call => call.target && anchors.some(piece =>
      piece.path === call.alias && piece.start <= call.loc.start && call.loc.end <= piece.end)).map(call => call.target));
    const evidence = [...packet.evidence], limits = packet.coverage.limits;
    let chars = packet.coverage.evidenceChars, omitted = 0;
    for (const target of targets) {
      if (!cache.has(target)) cache.set(target, candidates(index, target));
      const additions = cache.get(target).filter(piece => !evidence.some(e =>
        e.path === piece.path && e.start <= piece.start && piece.end <= e.end));
      const size = additions.reduce((n, piece) => n + piece.source.length, 0);
      if (additions.some(e => e.source.length > limits.maxExcerptChars) ||
          chars + size > limits.maxEvidenceChars || evidence.length + additions.length > limits.maxEvidenceItems) {
        omitted += additions.length;
        continue;
      }
      for (const piece of additions) evidence.push({id: 'virtual-' + (evidence.length - packet.evidence.length + 1), ...piece});
      chars += size;
    }
    if (!omitted && evidence.length === packet.evidence.length) return packet;
    const coverage = {...packet.coverage, evidenceItems: evidence.length, evidenceChars: chars};
    if (omitted) Object.assign(coverage, {incomplete: true, truncated: true, omittedVirtualEvidence: omitted});
    return {...packet, coverage, evidence};
  });
}

function build(projectId, sources, options) {
  const output = buildQueue(projectId, sources, options);
  return {...output, packets: enrich(output.packets, sources)};
}

module.exports = {build, enrich};
