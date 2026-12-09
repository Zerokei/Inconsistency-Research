'use strict';

const assert = require('node:assert/strict');
const {execFileSync, spawnSync} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const {gunzipSync} = require('node:zlib');
const {ROOT, compiler, sha} = require('../73-smt-path-feasibility/ast.cjs');
const {harness} = require('../73-smt-path-feasibility/check.cjs');
const {bound} = require('../74-smt-normal-return/sources.cjs');

const inputPath = path.join(__dirname, 'smt-inputs.json');
const routePath = path.join(ROOT, 'experiments/117-source-authorization-triage/routing.json.gz');
const baselineDir = path.join(ROOT, 'experiments/116-cross-contract-source-authorization');
const file = 'Slice.sol';

function checkProjection(backend, budget, symbols, facts, property) {
  const source = harness({
    symbols: Object.entries(symbols).map(([name, type]) => ({name, type})),
    terms: [...facts, `!(${property})`],
  });
  const position = Buffer.byteLength(source.slice(0, source.lastIndexOf('assert(false)')));
  const request = {
    language: 'Solidity',
    sources: {[file]: {content: source}},
    settings: {
      modelChecker: {
        engine: 'chc', solvers: ['smtlib2'], targets: ['assert'],
        timeout: budget.smt_timeout_ms, contracts: {[file]: ['PathCondition']},
        showProvedSafe: true, showUnsupported: true, showUnproved: true,
      },
      outputSelection: {'*': {'*': ['abi']}},
    },
  };
  let queries = 0;
  let failure = null;
  const result = JSON.parse(backend.compile(JSON.stringify(request), {
    smtSolver(query) {
      if (++queries > budget.queries_per_projection) {
        failure = 'query_budget';
        return {contents: 'unknown\n'};
      }
      // The compiler only receives the positive Horn proof status. No model,
      // value, trace, or proof-object requests are forwarded to Z3.
      if (/\(\s*get-|:(?:produce-models|produce-proofs|print-answer)\s+true\b/i.test(query)) {
        failure = 'solver_output_request';
        return {contents: 'unknown\n'};
      }
      const output = spawnSync('z3', [
        '-in', '-smt2', `-T:${Math.ceil(budget.smt_timeout_ms / 1000) + 1}`,
        'model=false', 'proof=false',
      ], {
        input: query, encoding: 'utf8', timeout: budget.z3_process_timeout_ms,
        maxBuffer: 64 * 1024,
      });
      const answer = output.stdout?.trim();
      if (output.error || output.status !== 0 || !['sat', 'unsat', 'unknown'].includes(answer)) {
        failure = output.error?.code === 'ETIMEDOUT' || answer === 'timeout'
          ? 'solver_timeout' : 'solver_error';
        return {contents: 'unknown\n'};
      }
      return {contents: answer === 'sat' ? 'sat\n' : 'unknown\n'};
    },
  }));
  const diagnostics = result.errors || [];
  if (diagnostics.some(row => row.severity === 'error' ||
      /not (?:yet )?supported|not implemented/i.test(row.message))) failure ||= 'checker_diagnostic';
  const proved = !failure && queries === budget.queries_per_projection && diagnostics.some(row =>
    row.sourceLocation?.file === file && row.sourceLocation.start === position &&
    row.message === 'CHC: Assertion violation check is safe!');
  return {
    status: proved ? 'proved' : 'unknown',
    reason: failure || (proved ? 'chc_assertion_safe' : 'no_assertion_proof'),
    harness_sha256: sha(source),
    queries,
  };
}

function run() {
  const input = fs.readFileSync(inputPath);
  const spec = JSON.parse(input);
  const route = gunzipSync(fs.readFileSync(routePath));
  assert.equal(sha(route), spec.routing_sha256);
  const {registry_version, projects} = JSON.parse(route);
  assert.equal(registry_version, spec.registry_version);
  const baseManifest = require(path.join(baselineDir, 'manifest.json'));
  const baseName = 'build-summary.json.gz';
  const baseline = JSON.parse(gunzipSync(bound(path.join(baselineDir, baseName),
    baseManifest.artifacts_sha256[baseName])));
  assert.equal(baseline.registry_version, registry_version);
  const backend = compiler(spec.compiler_version.split('+')[0]);
  assert.equal(backend.version(), spec.compiler_version);
  const solver = execFileSync('z3', ['-version'], {encoding: 'utf8'}).trim();
  assert.equal(solver, spec.solver_version);
  const priority = projects.reduce((sum, project) => sum + project.review, 0);
  const lines = Object.fromEntries(Object.entries(spec.sources).map(([id, source]) =>
    [id, bound(path.join(ROOT, source.path), source.sha256).toString('utf8').split('\n').length]));
  const reviewed = new Set();
  const pairs = spec.pairs.map(pair => {
    if (pair.scope === 'source_projection') {
      const project = projects.find(project => project.project_id === pair.project);
      const baseProject = baseline.projects.find(project => project.project_id === pair.project);
      assert.ok(project && baseProject);
      for (const task of pair.task_ids) {
        assert.ok(project.tasks.some(row => row.id === task), 'Source projection is outside the 117 priority queue');
        const original = baseProject.tasks.find(row => row.id === task);
        assert.equal(original?.entry.path, spec.sources[pair.source].path);
        assert.ok(pair.evidence_lines.some(([first, last]) =>
          first <= original.entry.startLine && original.entry.endLine <= last), 'Source projection misses the entry');
        assert.ok(!reviewed.has(task), 'Duplicate source projection task');
        reviewed.add(task);
      }
      for (const [first, last] of pair.evidence_lines)
        assert.ok(Number.isInteger(first) && Number.isInteger(last) &&
          first >= 1 && first <= last && last <= lines[pair.source]);
    }
    assert.ok(Object.hasOwn(pair.facts, pair.omit_in_weakened));
    return {
      id: pair.id,
      scope: pair.scope,
      ...(pair.task_ids && {task_ids: pair.task_ids}),
      represented: checkProjection(backend, spec, pair.symbols, Object.values(pair.facts), pair.property),
      weakened: checkProjection(backend, spec, pair.symbols, Object.entries(pair.facts)
        .filter(([name]) => name !== pair.omit_in_weakened).map(([, expression]) => expression), pair.property),
    };
  });
  return {
    registry_version,
    input_sha256: sha(input),
    routing_sha256: spec.routing_sha256,
    compiler: backend.version(),
    solver,
    experiment_117_priority: priority,
    source_projection_tasks: reviewed.size,
    proved_pairs: pairs.filter(pair => pair.represented.status === 'proved').length,
    weakened_unknown_pairs: pairs.filter(pair => pair.weakened.status === 'unknown').length,
    automatic_task_reductions: 0,
    pairs,
  };
}

if (require.main === module) {
  if (process.argv.length > 3) throw new Error('Usage: node smt.cjs [NEW_RESULT.json]');
  const json = JSON.stringify(run(), null, 2) + '\n';
  if (process.argv[2]) fs.writeFileSync(process.argv[2], json, {flag: 'wx'});
  else process.stdout.write(json);
}

module.exports = {run};
