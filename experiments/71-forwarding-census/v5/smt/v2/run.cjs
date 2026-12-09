'use strict';

const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { gzipSync } = require('node:zlib');
const { sha, compiler } = require('../../../../73-smt-path-feasibility/ast.cjs');
const { check } = require('../../../../73-smt-path-feasibility/check.cjs');
const { Projection } = require('../../../../73-smt-path-feasibility/slice.cjs');
const { bound } = require('../../../../74-smt-normal-return/sources.cjs');
const { plan } = require('../run.cjs');
const { compileContext, loadContexts } = require('./compile-context.cjs');
const { Conditions } = require('./conditions.cjs');

const manifest = require('./manifest.json');
const localFiles = ['manifest.json', 'compile-context.cjs', 'dispatch.cjs', 'conditions.cjs', 'run.cjs'];

function runPlan() {
  bound(path.join(__dirname, '../manifest.json'), manifest.parent_manifest_sha256);
  bound(path.join(__dirname, '../run.cjs'), manifest.parent_runner_sha256);
  return plan();
}

function evaluate(spots, budget) {
  // The original prefix query is run independently of all new assumptions.
  const base = check(new Projection().path(spots), budget);
  const reader = new Conditions(budget);
  const slice = reader.path(spots);
  const assumed = [...reader.assumedReceivers.values()];
  const conditionalBinding = spots.some((s) => s.frame.dispatch && s.frame.dispatch.binding !== 'explicit_new');
  const full = slice.terms.length || slice.complete ? check(slice, budget) : null;
  let status;
  let reason;
  if (base.status === 'infeasible') {
    status = 'infeasible';
    reason = 'prefix_proof';
  } else if (full?.status === 'infeasible') {
    const assumedProof = assumed.length || conditionalBinding;
    status = assumedProof ? 'unknown' : 'infeasible';
    reason = assumedProof ? 'conditional_incompatibility' : 'enhanced_proof';
  } else if (slice.gap || full?.local_model !== 'consistent') {
    status = 'unknown';
    reason = slice.gap || full?.reason || 'no_formula';
  } else if (slice.guards.length || slice.events.some((e) => e.kind === 'condition')) {
    status = 'conditional';
    reason = 'compatible_necessary_conditions';
  } else {
    status = 'unknown';
    reason = 'no_source_condition';
  }
  return {
    status, reason, complete: slice.complete, gap: slice.gap, assumed_receivers: assumed,
    conditional_binding: conditionalBinding,
    base: { status: base.status, reason: base.reason, queries: base.queries, formula_sha256: base.harness_sha256 },
    verdict: full?.reason || null, formula_sha256: full?.harness_sha256 || null,
    enhanced_queries: full?.queries || 0, queries: base.queries + (full?.queries || 0),
    guards: slice.guards.map(({ at, expression, stage }) => ({ at, expression, stage })),
    events: slice.events.filter((e) => ['selected_iteration_checked', 'condition', 'resolved_helper',
      'abstract_condition', 'loop_summary', 'assembly_abort'].includes(e.kind)),
    modifiers: slice.frames.flatMap((f, index) => f.modifiers.map((mod) => ({ index, ...mod }))),
  };
}

function run(destination) {
  if (fs.existsSync(destination)) throw Error('Use a new output directory');
  const started = performance.now();
  const code = new Map(localFiles.map((file) => [file, sha(fs.readFileSync(path.join(__dirname, file)))]));
  const { scope, selected, completion } = runPlan();
  const pinned = loadContexts(manifest);
  const solver = execFileSync('z3', ['-version'], { encoding: 'utf8' }).trim();
  assert.equal(solver.split(' ')[2], completion.runtime.z3);
  const backend = compiler(completion.runtime.backend_solc).version();
  const paths = [], builds = [];
  for (const project of scope.projects) {
    const group = selected.filter((r) => r.entry.project === project);
    if (!group.length) continue;
    const units = scope.units.filter((u) => u.project === project);
    const contexts = new Map();
    for (const digest of new Set(group.flatMap((r) => r.witness.call_path.map((f) => f.source_sha256)))) {
      const unit = units.find((u) => u.sha === digest);
      assert.ok(unit, 'Trace outside original source scope');
      const ctx = compileContext(unit, units, pinned);
      contexts.set(digest, ctx);
      if (ctx.compilationContext) builds.push(ctx.compilationContext);
    }
    for (const row of group) {
      const frames = row.witness.call_path;
      const failure = frames.map((f) => contexts.get(f.source_sha256)).find((ctx) => ctx.error);
      const record = { id: row.id, project, entry: row.entry.candidate_key };
      if (failure) Object.assign(record, { status: 'unknown', reason: failure.error, detail: failure.detail, queries: 0 });
      else {
        try {
          const spots = frames.map((f, i) => contexts.get(f.source_sha256).locate(f, i === frames.length - 1));
          assert.equal(spots[0].ctx.sha, row.entry.source_sha256);
          assert.equal(spots[0].frame.function, row.entry.signature);
          assert.equal(spots[0].frame.declaration, row.entry.declaration);
          Object.assign(record, evaluate(spots, completion.budget));
        } catch (error) {
          if (!/^(?:unmapped|unresolved|source_(?:function|callsite)_unresolved)/.test(error.message)) throw error;
          Object.assign(record, { status: 'unknown', reason: error.message, queries: 0 });
        }
      }
      paths.push(record);
    }
    console.log(project, group.length, 'paths processed');
  }
  for (const [file, digest] of code) bound(path.join(__dirname, file), digest);
  const result = { experiment: 71, revision: manifest.revision, registry_version: completion.registry_version,
    solver, backend, node: process.version, scope_projects: scope.projects.length, wall_ms: Math.round(performance.now() - started),
    code_sha256: Object.fromEntries(code),
    builds, paths };
  fs.mkdirSync(destination, { recursive: true });
  fs.writeFileSync(path.join(destination, 'results.json.gz'), gzipSync(JSON.stringify(result), { level: 9 }), { flag: 'wx' });
}

if (require.main === module) {
  if (process.argv.length !== 3) throw Error('Usage: node run.cjs NEW_DIRECTORY');
  run(path.resolve(process.argv[2]));
}

module.exports = { evaluate, runPlan };
