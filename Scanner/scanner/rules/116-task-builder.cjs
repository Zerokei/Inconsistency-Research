'use strict';

const { createHash } = require('node:crypto');

const DEFAULT_LIMITS = Object.freeze({
  maxEvidenceChars: 48_000,
  maxExcerptChars: 8_000,
  maxEvidenceItems: 64,
  maxEdges: 32,
  maxAncestorsPerEdge: 8,
  maxDependencies: 32,
  contextLines: 8,
});

const number = (n) => String(n).padStart(4, '0');
const hash = (value) => createHash('sha256').update(value).digest('hex');
const contains = (a, b) => a.unit === b.unit && a.start <= b.start && b.end <= a.end;
const intersects = (a, b) => a.unit === b.unit && a.start < b.end && b.start < a.end;

function sourceCatalog(sources) {
  const units = new Map();
  const ordered = [...sources].sort((a, b) => (a.path < b.path ? -1 : Number(a.path > b.path)));
  for (const { path, text } of ordered) {
    if (typeof path !== 'string' || !path || typeof text !== 'string' || units.has(path))
      throw Error('Each source must have unique path and text');
    units.set(path, { name: `source-${number(units.size + 1)}.sol`, text });
  }
  return units;
}

// The alias map is for local provenance. Task packets use only its neutral names.
function sourceAliases(sources) {
  return Object.fromEntries([...sourceCatalog(sources)].map(([path, unit]) => [unit.name, path]));
}

function findBounds(units, raw) {
  const unit = units.get(raw?.path);
  if (!unit) return null;
  const { start, end } = raw;
  if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start < 0 || start >= end || end > unit.text.length)
    return null;
  return { unit, start, end };
}

function declarationHeader(bounds) {
  if (!bounds) return null;
  const brace = bounds.unit.text.indexOf('{', bounds.start);
  return brace >= bounds.start && brace < bounds.end ? { ...bounds, end: brace + 1 } : bounds;
}

function lineStarts(unit) {
  if (!unit.lineStarts) {
    unit.lineStarts = [0];
    for (let index = unit.text.indexOf('\n'); index !== -1; index = unit.text.indexOf('\n', index + 1))
      unit.lineStarts.push(index + 1);
  }
  return unit.lineStarts;
}

function lineAt(unit, offset) {
  const starts = lineStarts(unit);
  let from = 0, to = starts.length;
  while (from < to) {
    const middle = (from + to) >>> 1;
    if (starts[middle] <= offset) from = middle + 1;
    else to = middle;
  }
  return from;
}

function location({ unit, start, end }) {
  return {
    path: unit.name, start, end, startLine: lineAt(unit, start), endLine: lineAt(unit, end - 1),
  };
}

function betweenSurrogates(text, offset) {
  const before = text.charCodeAt(offset - 1), after = text.charCodeAt(offset);
  return before >= 0xd800 && before <= 0xdbff && after >= 0xdc00 && after <= 0xdfff;
}

function head(bounds, chars) {
  return { ...bounds, end: Math.min(bounds.end, bounds.start + chars) };
}

function tail(bounds, chars) {
  return { ...bounds, start: Math.max(bounds.start, bounds.end - chars) };
}

function around(bounds, focus, lines, limit) {
  const starts = lineStarts(bounds.unit);
  const first = Math.max(0, lineAt(bounds.unit, focus.start) - 1 - lines);
  const last = lineAt(bounds.unit, focus.end - 1) + lines;
  const start = Math.max(bounds.start, starts[first]);
  const end = Math.min(bounds.end, starts[last] ?? bounds.unit.text.length);
  if (end - start <= limit) return { ...bounds, start, end };
  if (focus.end - focus.start >= limit) return head(focus, limit);
  const context = limit - (focus.end - focus.start);
  const clippedStart = Math.min(end - limit, Math.max(start, focus.start - Math.floor(context / 2)));
  return { ...bounds, start: clippedStart, end: clippedStart + limit };
}

function evidenceStore(limits) {
  let parts = [], chars = 0, order = 0;
  const locations = { complete: 0, partial: 0, omitted: 0, unavailable: 0 };

  function keep(bounds, role) {
    if (!bounds) return false;
    const part = { ...head(bounds, limits.maxExcerptChars), roles: new Set([role]), order: order++ };
    if (betweenSurrogates(part.unit.text, part.start)) part.start++;
    if (betweenSurrogates(part.unit.text, part.end)) part.end--;
    if (part.end <= part.start) return false;
    const containing = parts.find((existing) => contains(existing, part));
    if (containing) {
      containing.roles.add(role);
      return true;
    }
    const replaced = new Set(parts.filter((existing) => contains(part, existing)));
    const delta = part.end - part.start - [...replaced].reduce((sum, old) => sum + old.end - old.start, 0);
    if (chars + delta > limits.maxEvidenceChars || parts.length + 1 - replaced.size > limits.maxEvidenceItems)
      return false;
    for (const old of replaced) {
      part.order = Math.min(part.order, old.order);
      for (const oldRole of old.roles) part.roles.add(oldRole);
    }
    chars += delta;
    parts = [...parts.filter((old) => !replaced.has(old)), part];
    return true;
  }

  function frame(bounds, role, sites) {
    if (!bounds) return;
    const cap = limits.maxExcerptChars;
    if (bounds.end - bounds.start <= cap && keep(bounds, role)) return;
    const focus = sites.filter((site) => site && contains(bounds, site));
    const margin = Math.min(Math.max(1, Math.floor(cap / 4)), 1_600);
    for (const site of focus) keep(around(bounds, site, limits.contextLines, cap), role);
    keep(head(bounds, margin), role);
    keep(tail(bounds, margin), role);
  }

  function finish() {
    parts.sort((a, b) => a.order - b.order);
    const evidence = parts.map((part, index) => {
      part.id = `evidence-${number(index + 1)}`;
      return { id: part.id, ...location(part), source: part.unit.text.slice(part.start, part.end), roles: [...part.roles].sort() };
    });

    function ref(bounds, required = true) {
      if (!bounds) {
        if (required) locations.unavailable++;
        return null;
      }
      const hits = parts.filter((part) => intersects(part, bounds)).sort((a, b) => a.start - b.start);
      let through = bounds.start;
      for (const part of hits) {
        if (part.start > through) break;
        through = Math.max(through, part.end);
      }
      const coverage = through >= bounds.end ? 'complete' : hits.length ? 'partial' : 'omitted';
      locations[coverage]++;
      return { ...location(bounds), evidenceIds: hits.map(({ id }) => id), coverage };
    }

    return { evidence, evidenceChars: chars, locations, ref };
  }

  return { keep, frame, finish };
}

// Only project source facts and exact source references enter the task packet.
function frameLabel(frame) {
  return {
    receiver: frame.receiver,
    signature: frame.signature,
    ...(frame.kind ? { kind: frame.kind } : {}),
  };
}

function dependencyKey({ kind, entry, site }) {
  const key = (span) => span && [span.path, span.start, span.end];
  return JSON.stringify([kind, key(entry), key(site)]);
}

function selectEdges(edges, limit) {
  if (edges.length <= limit) return edges;
  const first = new Map(), alternatives = [];
  for (const edge of edges) {
    const key = dependencyKey({ site: edge.site });
    if (first.has(key)) alternatives.push(edge);
    else first.set(key, edge);
  }
  return [...first.values(), ...alternatives].slice(0, limit);
}

function selectDependencies(candidate, edges, limit) {
  const groups = [candidate.dependencies || [], ...edges.map(({ raw }) => raw.dependencies || [])]
    .map((group) => [...group].sort((a, b) => dependencyPriority(a) - dependencyPriority(b)));
  const entries = new Map();
  for (let index = 0; entries.size < limit && groups.some((group) => index < group.length); index++) {
    for (const group of groups) {
      if (!group[index]) continue;
      const key = dependencyKey(group[index]);
      if (!entries.has(key)) entries.set(key, group[index]);
      if (entries.size === limit) break;
    }
  }
  return entries;
}

function dependencyPriority({ kind = '', depth }) {
  // Prefer bindings and state or modifier context to deeper call-graph expansion.
  if (/^(?:receiver|configuration|selector|state|argument|return)_/.test(kind) || /modifier/.test(kind)) return 0;
  if (/^upstream_/.test(kind)) return 1;
  return depth ?? 2;
}

function buildTask(units, projectId, candidate, limits) {
  const find = (raw) => findBounds(units, raw);
  const entry = find(candidate.entry);
  const receiverDeclaration = declarationHeader(find(candidate.receiverDeclaration));
  const edgeList = candidate.edges || [];
  const edges = selectEdges(edgeList, limits.maxEdges).map((edge) => ({
    raw: edge,
    site: find(edge.site),
    frame: find(edge.callerEntry),
    allocation: find(edge.allocation),
    ancestors: (edge.ancestors || []).slice(0, limits.maxAncestorsPerEdge).map(relatedFrame),
  }));
  const dependencyEntries = selectDependencies(candidate, edges, limits.maxDependencies);
  const dependencies = new Map([...dependencyEntries].map(([key, raw], index) => [key, {
    ...relatedFrame(raw), id: `dependency-${number(index + 1)}`, from: raw.from && relatedFrame(raw.from),
  }]));
  const dependencyTotal = new Set([
    ...(candidate.dependencies || []), ...edgeList.flatMap((edge) => edge.dependencies || []),
  ].map(dependencyKey)).size;
  function relatedFrame(raw) {
    return { raw, entry: find(raw.entry), site: find(raw.site) };
  }

  const store = evidenceStore(limits);
  const dependencySites = [...dependencies.values()].flatMap(({ from, site }) => [from?.site, site]);
  if (entry) store.keep(head(entry, Math.max(1, Math.min(512, Math.floor(limits.maxEvidenceChars / 4)))), 'receiver_entry');
  for (const edge of edges) store.keep(edge.site, 'caller_site');
  store.frame(entry, 'receiver_entry', dependencySites);
  store.keep(receiverDeclaration, 'receiver_declaration');
  for (const edge of edges) store.keep(edge.allocation, 'receiver_allocation');
  for (const edge of edges) store.frame(edge.frame, 'caller_frame', [edge.site, ...dependencySites]);

  for (const edge of edges) for (const ancestor of edge.ancestors) store.keep(ancestor.site, 'ancestor_site');
  for (const dependency of dependencies.values()) {
    store.keep(dependency.site, 'dependency_site');
    store.keep(dependency.from?.site, 'dependency_call_site');
  }
  for (const edge of edges)
    for (const ancestor of edge.ancestors) store.frame(ancestor.entry, 'ancestor_frame', [ancestor.site, ...dependencySites]);
  for (const dependency of dependencies.values()) {
    store.frame(dependency.entry, 'dependency_frame', [dependency.site, ...dependencySites]);
    store.frame(dependency.from?.entry, 'dependency_caller_frame', dependencySites);
  }

  const { evidence, evidenceChars, locations, ref } = store.finish();
  function frameRef(frame) {
    return { ...frameLabel(frame.raw), entry: ref(frame.entry), site: ref(frame.site, Boolean(frame.raw.site)) };
  }
  function edgeRef({ raw, site, frame, allocation, ancestors }) {
    const dependenciesForEdge = [...new Set((raw.dependencies || []).map(dependencyKey))];
    const dependencyIds = dependenciesForEdge.map((key) => dependencies.get(key)?.id).filter(Boolean);
    const receiverExpression = raw.receiverExpression;
    const withExpression = typeof receiverExpression === 'string' && receiverExpression.length <= 256 &&
      site?.unit.text.slice(site.start, site.end).includes(receiverExpression);
    return {
      caller: raw.caller,
      signature: raw.signature,
      ...(raw.abiSignature ? { abiSignature: raw.abiSignature } : {}),
      ...(raw.mechanism || raw.kind ? { mechanism: raw.mechanism || raw.kind } : {}),
      ...(raw.resolution ? { resolution: raw.resolution } : {}),
      ...(raw.selector ? { selector: raw.selector } : {}),
      ...(withExpression ? { receiverExpression } : {}),
      ...(raw.allocation ? { allocation: ref(allocation) } : {}),
      site: ref(site),
      callerEntry: ref(frame),
      ancestors: ancestors.map(frameRef),
      dependencyIds,
      dependencyCount: dependenciesForEdge.length,
    };
  }
  const packet = {
    id: 'xcc116-' + hash(JSON.stringify([
      projectId, candidate.receiver, candidate.signature,
      candidate.entry?.path, candidate.entry?.start, candidate.entry?.end,
      candidate.receiverDeclaration?.path, candidate.receiverDeclaration?.start,
    ])).slice(0, 24),
    receiver: candidate.receiver,
    signature: candidate.signature,
    ...(candidate.declaration ? { declaration: candidate.declaration } : {}),
    ...(candidate.abiSignature ? { abiSignature: candidate.abiSignature } : {}),
    ...(candidate.selector ? { selector: candidate.selector } : {}),
    ...(candidate.stateMutability ? { stateMutability: candidate.stateMutability } : {}),
    ...(candidate.receiverDeclaration ? { receiverDeclaration: ref(receiverDeclaration) } : {}),
    entry: ref(entry),
    edges: edges.map(edgeRef),
    dependencies: [...dependencies.values()].map((dependency) => ({
      id: dependency.id,
      ...frameRef(dependency),
      ...(dependency.from ? { from: frameRef(dependency.from) } : {}),
    })),
    evidence,
  };
  const coverage = {
    edges: { total: edgeList.length, included: edges.length },
    ancestors: {
      total: edgeList.reduce((sum, edge) => sum + (edge.ancestors?.length || 0), 0),
      included: edges.reduce((sum, edge) => sum + edge.ancestors.length, 0),
    },
    dependencies: { total: dependencyTotal, included: dependencies.size },
    locations,
    evidenceItems: evidence.length,
    evidenceChars,
    limits,
  };
  coverage.truncated = Boolean(locations.partial || locations.omitted ||
    [coverage.edges, coverage.ancestors, coverage.dependencies].some(({ total, included }) => total !== included));
  coverage.incomplete = coverage.truncated || locations.unavailable > 0;
  return { ...packet, coverage };
}

function buildTasks(sources, detection, options = {}) {
  const limits = {};
  for (const [key, fallback] of Object.entries(DEFAULT_LIMITS)) {
    limits[key] = options[key] ?? fallback;
    if (!Number.isSafeInteger(limits[key]) || limits[key] < 0) throw Error(`Invalid evidence limit ${key}`);
  }
  const units = sourceCatalog(sources);
  const projectId = hash(JSON.stringify([options.scopeId ?? null, [...units].map(([path, unit]) => [path, hash(unit.text)])]));
  const tasks = detection.candidates.map((candidate) => buildTask(units, projectId, candidate, limits));
  if (new Set(tasks.map(({ id }) => id)).size !== tasks.length) throw Error('Duplicate source candidate identity');
  return tasks;
}

module.exports = { buildTasks, sourceAliases };
