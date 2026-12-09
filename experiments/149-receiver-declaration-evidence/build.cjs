'use strict';

const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const {build: buildQueue} = require('../134-receiver-decider-apply/build.cjs');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {sourceAliases} = require('../116-cross-contract-source-authorization/task-builder.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');

// Include only a contiguous comment immediately preceding the declaration.
function preceding(text, start) {
  const prefix = text.slice(0, start).trimEnd();
  if (!prefix || text.slice(prefix.length, start).split('\n').length > 2) return null;
  let from = prefix.lastIndexOf('\n') + 1;
  if (prefix.endsWith('*/')) {
    const first = prefix.lastIndexOf('/*');
    if (first < 0 || prefix.indexOf('*/', first) !== prefix.length - 2 ||
        prefix.slice(prefix.lastIndexOf('\n', first) + 1, first).trim()) return null;
    from = first;
  } else {
    if (!/^\s*\/\//.test(prefix.slice(from))) return null;
    while (from > 0) {
      const prior = prefix.lastIndexOf('\n', from - 2) + 1;
      if (!/^\s*\/\//.test(prefix.slice(prior, from - 1))) break;
      from = prior;
    }
  }
  return {start: from, end: prefix.length, source: text.slice(from, prefix.length)};
}

function parameters(view, fn) {
  return fn.parameters.parameters.map(p => {
    const loc = view.location(p.typeName);
    return view.text.slice(loc.start, loc.end).replace(/\s+/g, '');
  }).join(',');
}

function inherited(views, sourcePath, start, baseName) {
  const view = views.find(v => v.path === sourcePath);
  const contracts = (view?.tree.nodes || []).filter(n => n.nodeType === 'ContractDefinition');
  const owner = contracts.find(c => c.nodes.some(n => n.nodeType === 'FunctionDefinition' &&
    view.location(n).start === start));
  if (!owner) return null;
  const fn = owner.nodes.find(n => n.nodeType === 'FunctionDefinition' && view.location(n).start === start);
  const candidates = views.flatMap(v => v.tree.nodes.filter(n => n.nodeType === 'ContractDefinition' &&
    n.name === baseName).map(node => ({view: v, node})));
  const local = candidates.filter(c => c.view === view);
  const bases = local.length ? local : candidates;
  if (bases.length !== 1) return null;
  const base = bases[0];
  // A compiler-resolved ancestor or an explicitly named direct base is required.
  const direct = owner.baseContracts.some(b =>
    (b.baseName.name || b.baseName.namePath || '').split('.').at(-1) === baseName);
  if (!direct && !(base.view === view && owner.linearizedBaseContracts?.includes(base.node.id))) return null;
  const matches = base.node.nodes.filter(n => n.nodeType === 'FunctionDefinition' &&
    n.name === fn.name && parameters(base.view, n) === parameters(view, fn));
  if (matches.length !== 1) return null;
  const loc = base.view.location(matches[0]);
  const doc = preceding(base.view.text, loc.start);
  return doc && {path: base.view.path, ...doc};
}

function enrich(packets, sources) {
  const paths = sourceAliases(sources);
  const units = new Map(sources.map(s => [s.path, s.text]));
  let views;
  return packets.map(packet => {
    const evidence = [...packet.evidence];
    const limits = packet.coverage.limits;
    let chars = packet.coverage.evidenceChars, skipped = 0;
    function add(alias, doc, role) {
      if (!doc || evidence.some(e => e.path === alias && e.start <= doc.start && e.end >= doc.end)) return;
      if (evidence.length >= limits.maxEvidenceItems || doc.source.length > limits.maxExcerptChars ||
          chars + doc.source.length > limits.maxEvidenceChars) {
        skipped++;
        return;
      }
      const text = units.get(paths[alias]);
      const startLine = text.slice(0, doc.start).split('\n').length;
      evidence.push({id: 'declaration-doc-' + (evidence.length - packet.evidence.length + 1),
        path: alias, start: doc.start, end: doc.end, startLine,
        endLine: startLine + doc.source.split('\n').length - 1, source: doc.source, roles: [role]});
      chars += doc.source.length;
    }
    for (const [span, role] of [[packet.entry, 'receiver_documentation'],
                               [packet.receiverDeclaration, 'receiver_contract_documentation']]) {
      if (!span) continue;
      const unit = paths[span.path];
      const text = units.get(unit);
      if (text === undefined) throw Error('Unbound source alias: ' + span.path);
      const doc = preceding(text, span.start);
      add(span.path, doc, role);
      const tag = role === 'receiver_documentation' && doc?.source.match(/@inheritdoc\s+([\w$]+)/);
      if (!tag) continue;
      views ??= parseSources(sources).views;
      const base = inherited(views, unit, span.start, tag[1]);
      if (base) add(Object.keys(paths).find(k => paths[k] === base.path), base, 'inherited_receiver_documentation');
    }
    if (evidence.length === packet.evidence.length && !skipped) return packet;
    const coverage = {...packet.coverage, evidenceItems: evidence.length, evidenceChars: chars};
    if (skipped) Object.assign(coverage, {incomplete: true, truncated: true, omittedDocumentation: skipped});
    return {...packet, evidence, coverage};
  });
}

function build(projectId, sources, options) {
  const queue = buildQueue(projectId, sources, options);
  return {...queue, packets: enrich(queue.packets, sources)};
}

module.exports = {build, enrich, preceding};

if (require.main === module) {
  const packets = JSON.parse(zlib.gunzipSync(fs.readFileSync(
    path.join(__dirname, '../136-receiver-taint-evaluation/packets.json.gz'))));
  const inventory = require('../119-source-authorization-workload/inventory.json');
  const queue = require('../134-receiver-decider-apply/results.json');
  const byId = new Map(packets.map(p => [p.id, p]));
  const enriched = new Map();
  for (const group of queue.queues_by_project.filter(g => g.queued.length)) {
    const project = inventory.projects.find(p => p.project_id === group.project_id);
    for (const packet of enrich(group.queued.map(id => byId.get(id)), loadSources(project))) {
      enriched.set(packet.id, packet);
    }
  }
  if (enriched.size !== byId.size) throw Error('Incomplete documentation queue');
  fs.writeFileSync(process.argv[2] || path.join(__dirname, 'packets.json.gz'), zlib.gzipSync(
    JSON.stringify(packets.map(p => enriched.get(p.id))) + '\n'), {flag: 'wx'});
}
