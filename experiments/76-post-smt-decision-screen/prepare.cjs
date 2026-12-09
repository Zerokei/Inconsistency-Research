'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { gunzipSync } = require('node:zlib');
const { sha } = require('../73-smt-path-feasibility/ast.cjs');
const prior = '../71-forwarding-census/v5/smt/v2';
const { runPlan } = require(prior + '/run.cjs');
const { loadContexts, compileContext } = require(prior + '/compile-context.cjs');
const { receivers } = require(prior + '/dispatch.cjs');
const { entryGuards, directlyBound, compositionBound } = require('./conditions.cjs');

const frozenResult = 'f3910aa40cf3677c49adca76b69e9796cb1c92b08bf60cf32cdda4e4021d7e4c';
const raw = fs.readFileSync(path.join(__dirname, prior, 'run-1/results.json.gz'));
assert.equal(sha(raw), frozenResult);
const rows = JSON.parse(gunzipSync(raw)).paths.filter((r) => r.status === 'conditional');
const { scope, selected, selector, completion } = runPlan();
const pinned = loadContexts(require(prior + '/manifest.json'));
const sources = new Map(), packets = new Map(), routes = [];
function packet(term) {
  const id = sha(JSON.stringify(term));
  if (!packets.has(id)) packets.set(id, { id, term, direct: directlyBound(term), composed: compositionBound(term) });
  return id;
}
function singleFramePrefix(spots) {
  if (spots.length !== 1) return false;
  const { func, site } = spots[0], data = site.arguments[0], head = data?.arguments?.[0];
  return func.kind === 'function' && /^[a-f0-9]{8}$/.test(func.functionSelector || '') &&
    data?.expression?.typeDescriptions?.typeIdentifier?.startsWith('t_function_bytesconcat_') === true &&
    head?.nodeType === 'MemberAccess' && head.memberName === 'data' &&
    head.expression?.typeDescriptions?.typeIdentifier === 't_magic_message';
}
const selectedById = new Map(selected.map((p) => [p.id, p]));
for (const r of rows) {
  const frames = selectedById.get(r.id).witness.call_path;
  const units = scope.units.filter((u) => u.project === r.project);
  const spots = frames.map((frame, index) => {
    const key = r.project + '/' + frame.source_sha256;
    if (!sources.has(key)) {
      const unit = units.find((u) => u.sha === frame.source_sha256);
      assert.ok(unit);
      sources.set(key, compileContext(unit, units, pinned));
    }
    return sources.get(key).locate(frame, index === frames.length - 1);
  });
  const fixed = singleFramePrefix(spots);
  const { checks, gaps } = fixed ? { checks: [], gaps: [] } : entryGuards(spots[0], receivers(spots)[0]);
  routes.push({
    id: r.id, project: r.project, entry: r.entry, function: frames[0].function, fixed,
    root: spots[0].ctx.ref(spots[0].func), first_site: spots[0].ctx.ref(spots[0].site),
    checks: checks.map(({ term, ...provenance }) => ({ packet: packet(term), ...provenance })), gaps,
  });
}
const controls = Object.fromEntries(Object.entries(require('./controls.json')).map(([k, t]) => [k, packet(t)]));
const snapshot = { experiment: 76, parent_sha256: frozenResult,
  static_registry: { version: selector.registry_version, sha256: selector.registry_sha256 },
  compilation_registry: { version: completion.registry_version, sha256: completion.registry_sha256 },
  routes, controls, packets: [...packets.values()].sort((a, b) => a.id.localeCompare(b.id)) };
assert.equal(routes.length, 56);
assert.equal(new Set(routes.map((r) => r.entry)).size, 30);
const serialized = JSON.stringify(snapshot, null, 2) + '\n';
const file = path.join(__dirname, 'inputs.json');
if (process.argv[2] === 'freeze') fs.writeFileSync(file, serialized, { flag: 'wx' });
else if (process.argv[2] === 'check') assert.equal(fs.readFileSync(file, 'utf8'), serialized);
else throw Error('Usage: node prepare.cjs freeze|check');
console.log(JSON.stringify({ paths: routes.length, prefixFixed: routes.filter((r) => r.fixed).length,
  pathsWithQuestion: routes.filter((r) => r.checks.length).length, packets: packets.size, sha256: sha(serialized) }));
