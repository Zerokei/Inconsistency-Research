'use strict';

const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { gzipSync } = require('node:zlib');
const { sha, compiler } = require('../../../73-smt-path-feasibility/ast.cjs');
const { Projection } = require('../../../73-smt-path-feasibility/slice.cjs');
const { check } = require('../../../73-smt-path-feasibility/check.cjs');
const { bound, compile, frozenInputs } = require('../../../74-smt-normal-return/sources.cjs');
const { Completion } = require('../../../74-smt-normal-return/completion.cjs');

const SELECTOR = path.resolve(__dirname, '..');
const EXPERIMENTS = path.resolve(__dirname, '../../..');
const PREFIX = path.join(EXPERIMENTS, '73-smt-path-feasibility');
const COMPLETION = path.join(EXPERIMENTS, '74-smt-normal-return');
const manifest = require('./manifest.json');

const pinnedJson = (file, digest) => JSON.parse(bound(file, digest));
const uniqueEntries = (rows) => new Set(rows.map((r) => r.entry.candidate_key)).size;

function plan() {
  const selector = pinnedJson(path.join(SELECTOR, 'manifest.json'), manifest.selector.manifest_sha256);
  const output = pinnedJson(path.join(SELECTOR, 'run-1/results.json'), manifest.selector.results_sha256);
  const completion = pinnedJson(path.join(COMPLETION, 'manifest.json'), manifest.smt.manifest_sha256);
  for (const [name, digest] of Object.entries(manifest.smt.component_sha256)) {
    bound(path.join(COMPLETION, name), digest);
  }
  const supplement = pinnedJson(path.join(PREFIX, 'centrifuge-imports/manifest.json'), completion.supplement_manifest_sha256);
  const prefix = pinnedJson(path.join(PREFIX, 'manifest.json'), completion.parent_manifest_sha256);
  for (const [name, digest] of Object.entries(supplement.parent_code_sha256)) {
    bound(path.join(PREFIX, name), digest);
  }

  assert.equal(output.revision, selector.revision);
  assert.equal(output.registry_version, selector.registry_version);
  assert.equal(selector.registry_version, manifest.selector.registry_version);
  assert.equal(completion.registry_version, manifest.smt.registry_version);
  assert.equal(completion.registry_sha256, supplement.registry_sha256);
  assert.equal(output.scope_sha256, selector.scope_sha256);
  assert.equal(selector.scope_sha256, completion.scope_sha256);
  assert.equal(completion.scope_sha256, prefix.scope_sha256);
  assert.equal(completion.paths_sha256, prefix.paths_sha256);

  const { scope, rows } = frozenInputs();
  const retained = new Set(output.retained_path_ids);
  assert.equal(retained.size, output.retained_path_ids.length);
  const partition = [...retained, ...Object.keys(output.fixed_prefix_proofs)].sort();
  assert.deepEqual(partition, rows.map((r) => r.id).sort(), 'v5 output must partition the frozen path universe');
  const selected = rows.filter((r) => retained.has(r.id));
  assert.equal(scope.projects.length, manifest.selector.projects);
  assert.equal(selected.length, manifest.selector.paths);
  assert.equal(uniqueEntries(selected), manifest.selector.entries);
  return { scope, rows, selected, selector, completion };
}

function evaluate(spots, budget) {
  const base = check(new Projection().path(spots), budget);
  const slice = new Completion(budget).path(spots);
  const normal = slice.terms.length || slice.complete ? check(slice, budget) : null;
  let status;
  let reason;
  if (base.status === 'infeasible' || normal?.status === 'infeasible') {
    status = 'infeasible';
    reason = base.status === 'infeasible' ? 'prefix_proof' : (slice.complete ? 'enhanced_proof' : 'modifier_prefix_proof');
  } else if (slice.gap || normal?.local_model !== 'consistent') {
    status = 'unknown';
    reason = slice.gap || normal?.reason || 'no_formula';
  } else if (slice.guards.length || slice.events.some((event) => event.kind === 'condition')) {
    status = 'conditional';
    reason = 'compatible_necessary_conditions';
  } else {
    status = 'unknown';
    reason = 'no_source_condition';
  }
  return {
    status, reason, complete: slice.complete, gap: slice.gap,
    base: { status: base.status, reason: base.reason, queries: base.queries, formula_sha256: base.harness_sha256 },
    verdict: normal?.reason || null, formula_sha256: normal?.harness_sha256 || null,
    enhanced_queries: normal?.queries || 0, queries: base.queries + (normal?.queries || 0),
  };
}

function checkPath(row, contexts, budget) {
  const frames = row.witness.call_path;
  const failure = frames.map((f) => contexts.get(f.source_sha256)).find((ctx) => ctx.error);
  if (failure) {
    return { status: 'unknown', reason: failure.error, detail: failure.detail, complete: false, queries: 0 };
  }
  try {
    const spots = frames.map((f, i) => contexts.get(f.source_sha256).locate(f, i === frames.length - 1));
    assert.equal(spots[0].ctx.sha, row.entry.source_sha256);
    assert.equal(spots[0].frame.function, row.entry.signature);
    assert.equal(spots[0].frame.declaration, row.entry.declaration);
    return evaluate(spots, budget);
  } catch (error) {
    if (!/^(?:unmapped|unresolved|source_(?:function|callsite)_unresolved)/.test(error.message)) throw error;
    return { status: 'unknown', reason: error.message, complete: false, queries: 0 };
  }
}

function run(destination) {
  if (fs.existsSync(destination)) throw Error('Use a new output directory');
  const begin = performance.now();
  const { scope, selected, completion } = plan();
  const solver = execFileSync('z3', ['-version'], { encoding: 'utf8' }).trim();
  assert.equal(solver.split(' ')[2], completion.runtime.z3);
  const backend = compiler(completion.runtime.backend_solc).version();
  const paths = [];
  const projects = [];
  for (const project of scope.projects) {
    const group = selected.filter((row) => row.entry.project === project);
    projects.push({ project, paths: group.length, entries: uniqueEntries(group) });
    if (!group.length) continue;
    const units = scope.units.filter((unit) => unit.project === project);
    const digests = new Set(group.flatMap((row) => row.witness.call_path.map((f) => f.source_sha256)));
    const contexts = new Map();
    for (const digest of digests) {
      const unit = units.find((u) => u.sha === digest);
      assert.ok(unit, 'Path outside the frozen source scope');
      contexts.set(digest, compile(unit, units));
    }
    for (const row of group) {
      paths.push({ id: row.id, project, entry: row.entry.candidate_key, ...checkPath(row, contexts, completion.budget) });
    }
    console.log(project, group.length, 'paths processed');
  }
  const result = {
    experiment: 71, revision: manifest.revision, registry_version: completion.registry_version,
    selector_results_sha256: manifest.selector.results_sha256, solver, backend, node: process.version,
    code_sha256: Object.fromEntries(['manifest.json', 'run.cjs'].map((name) => [
      name, sha(fs.readFileSync(path.join(__dirname, name))),
    ])),
    wall_ms: Math.round(performance.now() - begin), projects, paths,
  };
  fs.mkdirSync(destination, { recursive: true });
  fs.writeFileSync(path.join(destination, 'results.json.gz'), gzipSync(JSON.stringify(result), { level: 9 }), { flag: 'wx' });
}

if (require.main === module) {
  if (process.argv.length !== 3) throw Error('Usage: node run.cjs NEW_DIRECTORY');
  run(path.resolve(process.argv[2]));
}

module.exports = { plan, pinnedJson, SELECTOR, COMPLETION, PREFIX };
