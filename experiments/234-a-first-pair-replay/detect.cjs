'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {callerContext, indexSources, summarize} = require('../146-chiral-path-retrieval/graph.cjs');
const {filtered} = require('../202-intercontract-guarded-writes/guards.cjs');

const [stage, folder, helpers, seedsFile] = process.argv.slice(2);
const {summary} = require(path.join(helpers, 'local.cjs'));
const {externalFacts} = require(path.join(helpers, 'remote.cjs'));
const read = file => JSON.parse(fs.readFileSync(file));
const units = read(path.join(folder, 'units.json')).map(spec => {
  const bytes = fs.readFileSync(path.join(folder, spec.path));
  assert.equal(createHash('sha256').update(bytes).digest('hex'), spec.sha256);
  return {...spec, text:bytes.toString()};
});
const {views, unresolved} = parseSources(units);
assert.deepEqual(unresolved, []);
const index = indexSources(views);
const contexts = index.roots.filter(r => r.node.fullyImplemented !== false &&
  !r.methods.some(m => /^test(?:[A-Z_]|$)/.test(m.node.name || '')) &&
  !/^(?:Mock|Test|Harness|Exploit)(?:[A-Z_]|$)/.test(r.node.name)).map(r => callerContext(r, index));
const location = m => [m.loc.path, m.loc.startLine];
const entries = ctx => [...ctx.entries.values()].filter(m =>
  !['pure','view'].includes(m.node.stateMutability) && !m.node.constant);
const remote = (ctx, m) => m.view.mode === 'typed' ? externalFacts(ctx, m, contexts, new Set()) : [];

function seeds(ctx) {
  const methods = entries(ctx), candidates = [];
  for (const method of methods) {
    const local = summary(ctx, method);
    const records = [...local.writtenCells].filter(cell => cell.includes('['));
    const effects = remote(ctx, method).filter(fact => !fact.guard &&
      filtered(ctx, method, [{a:fact, obligation:'caller == '+fact.subject}]).length);
    if (records.length || effects.length) {
      candidates.push({signature:method.sig, location:location(method), records,
        cells:[...local.cells], guards:local.guards, effects});
    }
  }
  return {contract:ctx.runtime.node.name, location:location(ctx.runtime),
    entries:methods.length, seeds:candidates};
}

function descendants(ctx, method, kind) {
  const seen = new Set(), stack = [method];
  while (stack.length) {
    const next = stack.pop();
    if (seen.has(next)) continue;
    seen.add(next);
    for (const e of summarize(ctx, next, new Map()).edges) {
      if (e.context !== ctx) continue;
      const follows = kind === 'local'
        ? e.callee.node.nodeType === 'FunctionDefinition' && e.args.every(([k,v]) => k !== '@sender' || v === 'msg.sender')
        : e.args.some(([k,v]) => k === '@sender' && v === 'msg.sender');
      if (follows) stack.push(e.callee);
    }
  }
  return seen;
}

function add(index, key, value) {
  if (!index.has(key)) index.set(key, []);
  index.get(key).push(value);
}

function pairs(ctx, frozen) {
  assert.deepEqual([ctx.runtime.node.name, location(ctx.runtime)], [frozen.contract, frozen.location]);
  const localRefs = new Map(), remoteRefs = new Map();
  for (const b of entries(ctx)) {
    for (const g of summary(ctx, b).guards) add(localRefs, g.cell, {b,g});
    for (const fact of remote(ctx, b)) if (fact.guard) add(remoteRefs, fact.identity, {b,fact});
  }
  const results = [];
  for (const seed of frozen.seeds) {
    const a = ctx.entries.get(seed.signature);
    assert.deepEqual(location(a), seed.location);
    const byReference = new Map();
    function keep(b, kind, evidence) {
      if (a === b || descendants(ctx, a, kind).has(b) || descendants(ctx, b, kind).has(a)) return;
      if (filtered(ctx, a, [evidence]).length) add(byReference, b, evidence);
    }
    for (const cell of seed.records) {
      for (const {b,g} of localRefs.get(cell) || []) {
        if (g.authority && !seed.cells.includes(g.authority)) continue;
        if (seed.guards.some(other => other.cell === cell && other.predicate === g.predicate)) continue;
        keep(b, 'local', g);
      }
    }
    for (const effect of seed.effects) {
      for (const {b,fact} of remoteRefs.get(effect.identity) || []) {
        keep(b, 'external', {a:effect, b:fact, obligation:'caller == '+effect.subject});
      }
    }
    for (const [b,evidence] of byReference) {
      results.push({a:a.sig, b:b.sig, locations:{a:location(a), b:location(b)}, evidence});
    }
  }
  return {contract:frozen.contract, location:frozen.location, pairs:results};
}

let result;
if (stage === 'seeds' && !seedsFile) result = contexts.map(seeds);
else if (stage === 'pairs' && seedsFile) {
  const frozen = read(seedsFile);
  assert.equal(frozen.length, contexts.length);
  result = contexts.map((ctx, i) => pairs(ctx, frozen[i]));
} else throw new Error('expected seeds or pairs with a saved seed file');
process.stdout.write(JSON.stringify(result, null, 2)+'\n');
