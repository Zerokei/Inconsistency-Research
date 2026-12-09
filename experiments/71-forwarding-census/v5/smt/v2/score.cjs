'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { gunzipSync } = require('node:zlib');
const { sha } = require('../../../../73-smt-path-feasibility/ast.cjs');
const { bound } = require('../../../../74-smt-normal-return/sources.cjs');
const { runPlan } = require('./run.cjs');
const { loadContexts } = require('./compile-context.cjs');
const { pinnedJson, SELECTOR, PREFIX } = require('../run.cjs');
const manifest = require('./manifest.json');

const counts = (rows) => Object.fromEntries(['infeasible', 'conditional', 'unknown'].map((status) =>
  [status, rows.filter((r) => r.status === status).length]));
const ids = (rows) => rows.map((r) => r.id).sort();
const kept = (rows) => rows.filter((r) => r.status !== 'infeasible');
const scopeSize = (rows) => ({ paths: rows.length, entries: new Set(rows.map((r) => r.entry)).size });

function score(directory) {
  const raw = fs.readFileSync(path.join(directory, 'results.json.gz'));
  const fresh = JSON.parse(gunzipSync(raw));
  const { scope, rows, selected, selector, completion } = runPlan();
  assert.equal(fresh.revision, manifest.revision);
  assert.equal(fresh.registry_version, completion.registry_version);
  assert.equal(fresh.scope_projects, scope.projects.length);
  assert.deepEqual(ids(fresh.paths), ids(selected));
  for (const [name, digest] of Object.entries(fresh.code_sha256)) bound(path.join(__dirname, name), digest);
  const input = new Map(selected.map((r) => [r.id, r]));
  for (const r of fresh.paths) {
    assert.equal(r.project, input.get(r.id).entry.project);
    assert.equal(r.entry, input.get(r.id).entry.candidate_key);
    assert.ok(['infeasible', 'conditional', 'unknown'].includes(r.status));
    assert.ok(Number.isInteger(r.queries) && r.queries >= 0);
    if (r.status === 'conditional') {
      assert.ok(r.complete && r.enhanced_queries && r.verdict === 'compatible_necessary_conditions');
    } else if (r.status === 'infeasible' && r.reason === 'prefix_proof') {
      assert.ok(r.base?.reason === 'explicit_assertion_proof' && r.base.queries > 0);
    } else if (r.status === 'infeasible') {
      assert.ok(r.verdict === 'explicit_assertion_proof' && r.enhanced_queries > 0);
      assert.ok(!r.assumed_receivers.length && !r.conditional_binding);
    }
  }
  const contexts = loadContexts(manifest);
  assert.deepEqual(fresh.builds.map((b) => b.root).sort(), [...contexts.keys()].sort());
  for (const build of fresh.builds) {
    const context = contexts.get(build.root);
    assert.equal(build.entrypoint, context.entrypoint);
    assert.equal(build.compiler.split('+')[0], context.compiler.candidate);
    assert.deepEqual(build.companions, context.companions);
    const available = new Map(context.files.map((f) => [f.path, f.sha256]));
    assert.equal(new Set(build.files.map((f) => f.path)).size, build.files.length);
    assert.ok(build.files.some((f) => f.path === build.entrypoint && f.sha256 === build.root));
    for (const f of build.files) assert.equal(available.get(f.path), f.sha256);
  }

  // The parent result and the controls are read only after the new run.
  const base = path.resolve(__dirname, '../run-1');
  const before = JSON.parse(gunzipSync(bound(path.join(base, 'results.json.gz'), manifest.evaluation_only.parent_result_sha256)));
  const baseline = pinnedJson(path.join(base, 'evaluation.json'), manifest.evaluation_only.parent_evaluation_sha256);
  assert.deepEqual(ids(before.paths), ids(selected));
  assert.deepEqual(baseline.statuses, counts(before.paths));

  const previous = new Map(before.paths.map((r) => [r.id, r]));
  const byId = new Map(fresh.paths.map((r) => [r.id, r]));
  const survivors = new Set(ids(kept(fresh.paths)));
  const unknowns = before.paths.filter((r) => r.status === 'unknown');
  const initialByReason = {};
  for (const r of unknowns) {
    const cohort = initialByReason[r.reason] ||= { paths: 0, infeasible: 0, conditional: 0, unknown: 0 };
    cohort.paths++;
    cohort[byId.get(r.id).status]++;
  }
  const newExclusions = ids(fresh.paths.filter((r) => r.status === 'infeasible' && previous.get(r.id).status !== 'infeasible'));
  const restored = ids(fresh.paths.filter((r) => r.status !== 'infeasible' && previous.get(r.id).status === 'infeasible'));
  const changed = fresh.paths.filter((r) => r.status !== previous.get(r.id).status).map((r) =>
    ({ id: r.id, project: r.project, before: previous.get(r.id).status, before_reason: previous.get(r.id).reason,
      after: r.status, after_reason: r.reason, receiver_conditional: Boolean(r.assumed_receivers?.length || r.conditional_binding) }));

  const evalOnly = selector.evaluation_only;
  const v4 = pinnedJson(path.join(SELECTOR, '../v4/evaluation.json'), evalOnly.v4_evaluation_sha256);
  const oracle = pinnedJson(path.join(PREFIX, 'oracle.json'), evalOnly.completion_oracle_sha256);
  const direct = v4.baseline.original_registered_business_branches;
  const registered = Object.values(direct).flat();
  assert.deepEqual(registered.slice().sort(), Object.values(oracle.registered_branches).flat().sort());
  const siblings = oracle.compatible_siblings.map((r) => r.id);
  const controls = [...registered, ...siblings];
  assert.equal(new Set(controls).size, 15);
  assert.ok(controls.every((id) => input.has(id)));
  const utb = v4.case_081.paths.filter((r) => r.branch_review === 'source_consistent_if_configured').map((r) => r.witness_id);
  assert.equal(utb.length, 2);
  const selectorOracle = pinnedJson(path.join(SELECTOR, '../oracle.json'), evalOnly.selector_oracle_sha256);
  const tail = selectorOracle.composite_gt.required_call_trace.at(-1);
  const converter = rows.filter((r) =>
    r.witness.call.source_sha256 === tail.source.sha256 && r.witness.call.line === tail.selector_callsite).map((r) => r.id);
  function preservation(group) {
    const lost = group.filter((id) => !survivors.has(id));
    return { total: group.length, retained: group.length - lost.length, lost };
  }

  return {
    revision: manifest.revision, registry_version: fresh.registry_version, result_sha256: sha(raw),
    input: { projects: scope.projects.length, ...scopeSize(fresh.paths) },
    statuses_before: counts(before.paths), statuses_after: counts(fresh.paths), previous_unknowns: initialByReason,
    submitted: fresh.paths.filter((r) => r.queries > 0).length,
    queries: fresh.paths.reduce((n, r) => n + r.queries, 0), wall_ms: fresh.wall_ms,
    retained: scopeSize(kept(fresh.paths)), new_exclusions: newExclusions, restored, changed,
    conditional_receiver_count: changed.filter((r) => r.after === 'conditional' && r.receiver_conditional).length,
    controls: preservation(controls), direct_gt: Object.fromEntries(Object.entries(direct).map(([gt, group]) =>
      [gt, preservation(group)])), case_081: preservation(utb),
    composite_056: { terminal: preservation(converter), full_path_present: baseline.composite_056.full_path_present },
  };
}

if (require.main === module) {
  const directory = path.resolve(process.argv[2] || path.join(__dirname, 'run-1'));
  if (process.argv.length > 4 || (process.argv[3] && process.argv[3] !== '--write'))
    throw Error('Usage: node score.cjs DIRECTORY [--write]');
  const value = score(directory);
  const summary = JSON.stringify(value, null, 2) + '\n';
  const output = path.join(directory, 'evaluation.json');
  if (process.argv[3] === '--write') fs.writeFileSync(output, summary, { flag: 'wx' });
  else assert.equal(fs.readFileSync(output, 'utf8'), summary);
  const { statuses_before, statuses_after, retained, new_exclusions, controls, submitted, queries } = value;
  console.log(JSON.stringify({ statuses_before, statuses_after, retained, new_exclusions, controls, submitted, queries }));
  if (controls.lost.length || value.case_081.lost.length || value.composite_056.terminal.lost.length) process.exitCode = 1;
}
