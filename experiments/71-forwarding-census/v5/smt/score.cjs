'use strict';

const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { isDeepStrictEqual } = require('node:util');
const { gunzipSync } = require('node:zlib');
const { sha } = require('../../../73-smt-path-feasibility/ast.cjs');
const { bound } = require('../../../74-smt-normal-return/sources.cjs');
const { plan, pinnedJson, SELECTOR, COMPLETION, PREFIX } = require('./run.cjs');
const manifest = require('./manifest.json');

const ids = (paths) => paths.map((r) => r.id).sort();
const profile = (paths) => ({ paths: paths.length, entries: new Set(paths.map((r) => r.entry)).size });
const statusCounts = (paths) => Object.fromEntries(
  ['infeasible', 'conditional', 'unknown'].map((status) => [status, paths.filter((r) => r.status === status).length])
);

function solverRecord(row) {
  const keys = ['status', 'reason', 'complete', 'gap', 'base', 'verdict', 'formula_sha256', 'enhanced_queries'];
  return { ...Object.fromEntries(keys.map((k) => [k, row[k]])), queries: row.queries || 0 };
}

function score(directory) {
  const raw = fs.readFileSync(path.join(directory, 'results.json.gz'));
  const fresh = JSON.parse(gunzipSync(raw));
  const { scope, rows, selected, selector, completion } = plan();
  assert.equal(fresh.revision, manifest.revision);
  assert.equal(fresh.registry_version, completion.registry_version);
  assert.equal(fresh.selector_results_sha256, manifest.selector.results_sha256);
  for (const [name, digest] of Object.entries(fresh.code_sha256)) bound(path.join(__dirname, name), digest);
  assert.deepEqual(ids(fresh.paths), ids(selected));
  assert.deepEqual(fresh.projects.map((p) => p.project), scope.projects);

  const source = new Map(selected.map((r) => [r.id, r]));
  for (const row of fresh.paths) {
    const input = source.get(row.id);
    assert.equal(row.entry, input.entry.candidate_key);
    assert.equal(row.project, input.entry.project);
    assert.ok(['infeasible', 'conditional', 'unknown'].includes(row.status));
    assert.ok(Number.isInteger(row.queries) && row.queries >= 0);
    if (row.status === 'infeasible') {
      const prefixProof = row.base?.reason === 'explicit_assertion_proof' && row.base.queries > 0;
      const normalProof = row.verdict === 'explicit_assertion_proof' && row.enhanced_queries > 0;
      assert.ok(prefixProof || normalProof, 'Excluded path lacks a fresh proof');
    }
  }
  for (const project of fresh.projects) {
    const measured = profile(fresh.paths.filter((r) => r.project === project.project));
    assert.deepEqual(measured, { paths: project.paths, entries: project.entries });
  }

  // Historical verdicts and the evaluation labels are read only here.
  const evaluation = selector.evaluation_only;
  const old = JSON.parse(gunzipSync(bound(path.join(COMPLETION, 'run-1/results.json.gz'), evaluation.completion_results_sha256)));
  assert.deepEqual(ids(old.paths), ids(rows));
  const oracle = pinnedJson(path.join(PREFIX, 'oracle.json'), evaluation.completion_oracle_sha256);
  const v4 = pinnedJson(path.join(SELECTOR, '../v4/evaluation.json'), evaluation.v4_evaluation_sha256);
  const projection = pinnedJson(path.join(SELECTOR, 'run-1/evaluation.json'), manifest.evaluation_only.selector_evaluation_sha256);
  const selectorOracle = pinnedJson(path.join(SELECTOR, '../oracle.json'), evaluation.selector_oracle_sha256);
  assert.equal(projection.results_sha256, manifest.selector.results_sha256);

  const kept = fresh.paths.filter((r) => r.status !== 'infeasible');
  const retained = new Set(ids(kept));
  const judged = new Map(fresh.paths.map((r) => [r.id, r]));
  const excluded = ids(fresh.paths.filter((r) => r.status === 'infeasible'));
  const oldExcluded = ids(old.paths.filter((r) => r.status === 'infeasible' && source.has(r.id)));
  const previously = new Map(old.paths.map((r) => [r.id, r]));
  const changed = fresh.paths.filter((r) => !isDeepStrictEqual(solverRecord(r), solverRecord(previously.get(r.id))));

  function preservation(members) {
    assert.equal(new Set(members).size, members.length);
    return { total: members.length, retained: members.filter((id) => retained.has(id)).length,
      lost: members.filter((id) => !retained.has(id)).sort(),
      verdicts: statusCounts(members.map((id) => judged.get(id) || {})) };
  }
  const direct = Object.values(oracle.registered_branches).flat();
  const siblings = oracle.compatible_siblings.map((r) => r.id);
  const knownGts = v4.baseline.original_registered_business_branches;
  assert.deepEqual(Object.values(knownGts).flat().sort(), direct.slice().sort());
  assert.equal(direct.length, 5);
  assert.equal(siblings.length, 10);
  const utb = v4.case_081.paths.filter((r) => r.branch_review === 'source_consistent_if_configured').map((r) => r.witness_id);
  assert.equal(utb.length, 2);
  assert.ok(utb.every((id) => siblings.includes(id)));
  const composite = selectorOracle.composite_gt;
  const tail = composite.required_call_trace.at(-1);
  const converter = rows.filter((r) => r.witness.call.source_sha256 === tail.source.sha256 &&
    r.witness.call.line === tail.selector_callsite).map((r) => r.id);
  const unknownReasons = {};
  for (const row of kept.filter((r) => r.status === 'unknown')) {
    unknownReasons[row.reason] = (unknownReasons[row.reason] || 0) + 1;
  }
  return {
    experiment: 71, revision: fresh.revision, registry_version: fresh.registry_version, results_sha256: sha(raw),
    input: { projects: scope.projects.length, ...profile(fresh.paths) },
    solver: { submitted_paths: fresh.paths.filter((r) => r.queries > 0).length,
      queries: fresh.paths.reduce((n, r) => n + r.queries, 0), wall_ms: fresh.wall_ms },
    statuses: statusCounts(fresh.paths), unknown_reasons: unknownReasons, retained: profile(kept),
    comparison: { projected: projection.after_frozen_smt.after,
      matches_projected_counts: isDeepStrictEqual(profile(kept), projection.after_frozen_smt.after),
      matches_frozen_exclusions: isDeepStrictEqual(excluded, oldExcluded),
      changed_solver_records: changed.map((r) => r.id).sort() },
    controls: { all: preservation([...direct, ...siblings]), registered: preservation(direct),
      siblings: preservation(siblings), case_081: preservation(utb) },
    original_gt: Object.fromEntries(Object.entries(knownGts).map(([id, members]) => [id, preservation(members)])),
    composite_056: { terminal: preservation(converter), full_path_present: projection.composite_056.connected_after > 0 },
  };
}

if (require.main === module) {
  if (process.argv.length < 3 || process.argv.length > 4 || (process.argv[3] && process.argv[3] !== '--write')) {
    throw Error('Usage: node score.cjs DIRECTORY [--write]');
  }
  const directory = path.resolve(process.argv[2]);
  const value = score(directory);
  const summary = JSON.stringify(value, null, 2) + '\n';
  const output = path.join(directory, 'evaluation.json');
  if (process.argv[3] === '--write') fs.writeFileSync(output, summary, { flag: 'wx' });
  else assert.equal(fs.readFileSync(output, 'utf8'), summary);
  console.log(JSON.stringify({
    input: value.input, solver: value.solver, statuses: value.statuses, retained: value.retained,
    comparison: value.comparison, controls: value.controls,
  }));
  if (value.controls.all.lost.length) process.exitCode = 1;
}
