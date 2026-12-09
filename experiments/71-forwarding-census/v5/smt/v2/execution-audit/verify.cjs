'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { gunzipSync } = require('node:zlib');
const { sha, span } = require('../../../../../73-smt-path-feasibility/ast.cjs');
const { harness } = require('../../../../../73-smt-path-feasibility/check.cjs');
const { compileContext, loadContexts } = require('../compile-context.cjs');
const { Conditions } = require('../conditions.cjs');
const { runPlan } = require('../run.cjs');
const manifest = require('../manifest.json');
const oracle = require('../../../../../73-smt-path-feasibility/oracle.json');

const bytes = fs.readFileSync(path.join(__dirname, '../run-1/results.json.gz'));
assert.equal(sha(bytes), 'f3910aa40cf3677c49adca76b69e9796cb1c92b08bf60cf32cdda4e4021d7e4c');
const rows = JSON.parse(gunzipSync(bytes)).paths.filter((r) => r.status === 'conditional');
const report = fs.readFileSync(path.join(__dirname, 'REPORT.md'), 'utf8');
const matrix = [...report.matchAll(/^\| (\d+) \| `([a-f0-9]{10})` \| `([\d→]+)` \| [^\n]+ \| ([^|\n]+) \|$/gm)];
assert.equal(rows.length, 56);
assert.equal(matrix.length, rows.length);
assert.equal(new Set(rows.map((r) => r.id.slice(0, 10))).size, rows.length);

const { scope, selected, completion } = runPlan();
const byId = new Map(selected.map((r) => [r.id, r]));
const pinned = loadContexts(manifest);
const compiled = new Map();
const controls = new Set([...Object.values(oracle.registered_branches).flat(), ...oracle.compatible_siblings.map((r) => r.id)]);
const sameTextAndSite = new Map();
const events = new Map();
const weakened = new Map();
const incompleteBindings = [];
const fixedRows = new Set();
let frameCount = 0;
let receiverDependent = 0;

function countPaths(counts, labels) {
  for (const label of new Set(labels)) counts.set(label, (counts.get(label) || 0) + 1);
}

// Check the specific source argument for a fixed prefix in a directly dispatched ABI frame.
function forwardsEntrySelector(spots) {
  if (spots.length !== 1) return false;
  const { func, site } = spots[0];
  if (func.kind !== 'function' || !/^[a-f0-9]{8}$/.test(func.functionSelector || '')) return false;
  const data = site.arguments[0];
  const concat = data?.expression?.typeDescriptions?.typeIdentifier || '';
  const head = data?.arguments?.[0];
  return concat.startsWith('t_function_bytesconcat_') &&
    head?.nodeType === 'MemberAccess' && head.memberName === 'data' &&
    head.expression.typeDescriptions?.typeIdentifier === 't_magic_message';
}

for (const [i, row] of rows.entries()) {
  const frames = byId.get(row.id).witness.call_path;
  const [, ordinal, shortId, locations, assessment] = matrix[i];
  assert.equal(Number(ordinal), i + 1);
  assert.equal(shortId, row.id.slice(0, 10));
  assert.equal(locations, frames.map((f) => f.line).join('→'));
  const units = scope.units.filter((u) => u.project === row.project);
  const spots = frames.map((f, index) => {
    const key = row.project + ':' + f.source_sha256;
    if (!compiled.has(key)) {
      const unit = units.find((u) => u.sha === f.source_sha256);
      assert.ok(unit);
      compiled.set(key, compileContext(unit, units, pinned));
    }
    return compiled.get(key).locate(f, index === frames.length - 1);
  });
  const slice = new Conditions(completion.budget).path(spots);
  assert.equal(sha(harness(slice)), row.formula_sha256);
  assert.ok(slice.complete && slice.frames.length === spots.length && slice.frames.every((f) => f.return_checked));
  frameCount += spots.length;
  if (row.assumed_receivers.length || row.conditional_binding) receiverDependent++;
  if (slice.frames.some((f) => f.arguments.some((a) => !a.bound))) incompleteBindings.push(i + 1);
  countPaths(events, slice.events.map((event) => event.kind));
  countPaths(weakened, slice.weakened);
  const sourceKey = JSON.stringify([row.project, row.entry, ...spots.map((s) =>
    [s.frame.declaration, s.frame.function, sha(s.ctx.literal(s.func)), span(s.site)[0] - span(s.func)[0]])]);
  if (!sameTextAndSite.has(sourceKey)) sameTextAndSite.set(sourceKey, []);
  sameTextAndSite.get(sourceKey).push(i + 1);
  const fixed = forwardsEntrySelector(spots);
  assert.equal(assessment === '固定选择器', fixed, 'Selector review differs at row ' + ordinal);
  if (fixed) fixedRows.add(row.id);
}

const remaining = rows.filter((r) => !fixedRows.has(r.id));
const retainedIds = new Set(remaining.map((r) => r.id));
assert.equal(fixedRows.size, 5);
assert.equal(controls.size, 15);
assert.ok([...controls].every((id) => retainedIds.has(id)));
const bridge = require('../../../../v4/evaluation.json').case_081.paths
  .filter((p) => p.branch_review === 'source_consistent_if_configured').map((p) => p.witness_id);
const tail = require('../../../../oracle.json').composite_gt.required_call_trace.at(-1);
const converter = selected.filter(({ witness }) =>
  witness.call.source_sha256 === tail.source.sha256 && witness.call.line === tail.selector_callsite);
assert.equal(bridge.length, 2);
assert.equal(converter.length, 1);
assert.ok(bridge.every((id) => retainedIds.has(id)) && retainedIds.has(converter[0].id));
console.log(JSON.stringify({
  paths: rows.length, entries: new Set(rows.map((r) => r.entry)).size, projects: new Set(rows.map((r) => r.project)).size,
  sourceUnitsInFrames: compiled.size, frameCount, receiverDependent, incompleteBindings,
  sourceCopies: [...sameTextAndSite.values()].filter((group) => group.length > 1),
  events: Object.fromEntries(events), weakened: Object.fromEntries(weakened),
  projected: { paths: remaining.length, entries: new Set(remaining.map((r) => r.entry)).size,
    controls: controls.size, registered: Object.keys(oracle.registered_branches).length,
    conditional081: bridge.length, terminal056: converter.length },
}, null, 2));
