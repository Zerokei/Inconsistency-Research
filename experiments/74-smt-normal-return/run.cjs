'use strict';

const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { gzipSync } = require('node:zlib');
const { execFileSync } = require('node:child_process');
const { sha, compiler } = require('../73-smt-path-feasibility/ast.cjs');
const { Projection } = require('../73-smt-path-feasibility/slice.cjs');
const { check } = require('../73-smt-path-feasibility/check.cjs');
const { bound, compile, frozenInputs } = require('./sources.cjs');
const { Completion } = require('./completion.cjs');
const manifest = require('./manifest.json'), budget = manifest.budget;
const parent = path.join(__dirname, '../73-smt-path-feasibility');
const round = (n) => Math.round(n * 1000) / 1000;
const localFiles = ['manifest.json', 'sources.cjs', 'completion.cjs', 'run.cjs'];

function evaluate(spots) {
  const base = check(new Projection().path(spots), budget);
  const slice = new Completion(budget).path(spots);
  const verdict = slice.terms.length || slice.complete ? check(slice, budget) : null;
  let status, reason;
  if (base.status === 'infeasible' || verdict?.status === 'infeasible') {
    status = 'infeasible';
    reason = base.status === 'infeasible' ? 'prefix_proof' : slice.complete ? 'enhanced_proof' : 'modifier_prefix_proof';
  } else if (slice.gap || verdict?.local_model !== 'consistent') {
    status = 'unknown'; reason = slice.gap || verdict?.reason || 'no_formula';
  } else if (slice.guards.length || slice.events.some((e) => e.kind === 'condition')) {
    status = 'conditional'; reason = 'compatible_necessary_conditions';
  } else {
    status = 'unknown'; reason = 'no_source_condition';
  }
  return { status, reason, base: { status: base.status, reason: base.reason, queries: base.queries, formula_sha256: base.harness_sha256 },
    verdict: verdict?.reason || null, enhanced_queries: verdict?.queries || 0,
    formula_sha256: verdict?.harness_sha256 || null, guards: slice.guards, events: slice.events, frames: slice.frames,
    complete: slice.complete, gap: slice.gap, weakened: slice.weakened,
    queries: base.queries + (verdict?.queries || 0), z3_ms: round(base.z3_ms + (verdict?.z3_ms || 0)) };
}
function run(destination) {
  if (fs.existsSync(destination)) throw Error('Use a new output directory');
  const start = performance.now();
  const supplement = JSON.parse(bound(path.join(parent, 'centrifuge-imports/manifest.json'), manifest.supplement_manifest_sha256));
  const previous = JSON.parse(bound(path.join(parent, 'manifest.json'), manifest.parent_manifest_sha256));
  for (const [name, digest] of Object.entries(supplement.parent_code_sha256)) bound(path.join(parent, name), digest);
  assert.equal(manifest.scope_sha256, previous.scope_sha256);
  assert.equal(manifest.paths_sha256, previous.paths_sha256);
  assert.equal(manifest.registry_sha256, supplement.registry_sha256);
  const { scope, rows } = frozenInputs();
  assert.equal(rows.length, budget.paths);
  assert.equal(new Set(rows.map((r) => r.entry.candidate_key)).size, budget.entries);
  assert.equal(scope.projects.length, budget.projects);
  const solver = execFileSync('z3', ['-version'], { encoding: 'utf8' }).trim();
  assert.equal(solver.split(' ')[2], manifest.runtime.z3);
  const backend = compiler(manifest.runtime.backend_solc).version();
  const timings = [], paths = [];
  for (const project of scope.projects) {
    const group = rows.filter((r) => r.entry.project === project);
    const time = { project, paths: group.length, entries: new Set(group.map((r) => r.entry.candidate_key)).size,
      frontend_ms: 0, analysis_ms: 0, z3_ms: 0, total_ms: 0 };
    timings.push(time);
    if (!group.length) continue;
    const begin = performance.now(), units = scope.units.filter((u) => u.project === project), contexts = new Map();
    for (const digest of new Set(group.flatMap((r) => r.witness.call_path.map((f) => f.source_sha256)))) {
      const unit = units.find((u) => u.sha === digest);
      assert.ok(unit);
      contexts.set(digest, compile(unit, units));
    }
    time.frontend_ms = round(performance.now() - begin);
    const before = performance.now();
    for (const r of group) {
      const frames = r.witness.call_path, failure = frames.map((f) => contexts.get(f.source_sha256)).find((c) => c.error);
      const out = { id: r.id, project, entry: r.entry.candidate_key, signature: r.entry.signature, depth: frames.length,
        conditional_dispatch: frames.some((f) => Boolean(f.dispatch)) };
      if (failure) Object.assign(out, { status: 'unknown', reason: failure.error, detail: failure.detail, complete: false });
      else {
        try {
          const spots = frames.map((f, i) => contexts.get(f.source_sha256).locate(f, i === frames.length - 1));
          assert.equal(spots[0].ctx.sha, r.entry.source_sha256);
          assert.equal(spots[0].frame.function, r.entry.signature);
          assert.equal(spots[0].frame.declaration, r.entry.declaration);
          Object.assign(out, evaluate(spots));
        } catch (e) {
          if (!/^(?:unmapped|unresolved|source_(?:function|callsite)_unresolved)/.test(e.message)) throw e;
          Object.assign(out, { status: 'unknown', reason: e.message, complete: false });
        }
      }
      time.z3_ms += out.z3_ms || 0;
      paths.push(out);
    }
    time.analysis_ms = round(performance.now() - before);
    time.total_ms = round(performance.now() - begin);
    time.z3_ms = round(time.z3_ms);
    console.log(project, group.length, time.total_ms + ' ms');
  }
  const result = { experiment: 74, registry_version: manifest.registry_version, solver, backend, node: process.version,
    code_sha256: Object.fromEntries(localFiles.map((name) => [name, sha(fs.readFileSync(path.join(__dirname, name)))])),
    wall_ms: round(performance.now() - start), projects: timings, paths };
  fs.mkdirSync(destination, { recursive: true });
  fs.writeFileSync(path.join(destination, 'results.json.gz'), gzipSync(JSON.stringify(result), { level: 9 }), { flag: 'wx' });
}
if (require.main === module) {
  if (process.argv.length !== 3) throw Error('Usage: node run.cjs NEW_DIRECTORY');
  run(path.resolve(process.argv[2]));
}
