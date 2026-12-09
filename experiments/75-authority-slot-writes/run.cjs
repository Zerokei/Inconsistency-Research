'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs'),
  path = require('node:path');
const { sha } = require('../73-smt-path-feasibility/ast.cjs');
const { scope, prepare, manifest, pinned } = require('./source.cjs');
const { analyzeProject } = require('./detector.cjs');
const entryKey = (h) => [h.entryContract, h.entryName, h.implementationHash].join('|');
const unique = (values) => [...new Set(values)];
function entries(hits) {
  return new Set(hits.map(entryKey));
}
function scan() {
  const fixed = scope(),
    projects = new Map(),
    parsing = {};
  for (const project of fixed.projects) {
    const units = fixed.units
      .filter((u) => u.project === project)
      .map((u) => prepare(u, process.env.AUTHORITY_AST_CACHE));
    for (const u of units) parsing[u.mode] = (parsing[u.mode] || 0) + 1;
    projects.set(project, analyzeProject(units));
  }
  return { projects, parsing };
}
function evaluate({ projects, parsing }, refs) {
  const perProject = [],
    matrix = [],
    controls = [],
    statuses = {},
    previousGroups = {},
    baselineDelta = { removed: 0, added: 0, retained: 0 };
  let creationEdges = 0,
    conditionalDepth = 0,
    unresolvedCalls = 0;
  for (const [p, result] of projects) {
    const hits = result.hits,
      raw = entries(hits),
      direct = entries(hits.filter((h) => h.status === 'review')),
      init = entries(
        hits.filter((h) => ['empty', 'initial_configuration'].includes(h.status) || h.phase)
      );
    const conditional = entries(hits.filter((h) => h.status.startsWith('conditional_'))),
      upstream = entries(hits.filter((h) => h.status === 'open_upstream_gate'));
    const old = new Set(
      refs.previous_direct
        .filter((x) => x.project === p)
        .map((x) => [x.contract, x.entry, x.implementation_sha256].join('|'))
    );
    const retained = [...old].filter((k) => direct.has(k)).length;
    for (const ref of refs.previous_direct.filter((x) => x.project === p)) {
      const k = [ref.contract, ref.entry, ref.implementation_sha256].join('|');
      const group = (previousGroups[ref.review_group] ||= {
        total: 0,
        direct: 0,
        initial_review: 0,
        both: 0,
      });
      group.total++;
      group.direct += Number(direct.has(k));
      group.initial_review += Number(init.has(k));
      group.both += Number(direct.has(k) && init.has(k));
    }
    perProject.push({
      project: p,
      structural: raw.size,
      direct: direct.size,
      initial_review: init.size,
      also_direct: [...init].filter((k) => direct.has(k)).length,
      conditional: conditional.size,
      upstream: upstream.size,
      previous_direct: old.size,
      retained,
      structural_sha256: sha(JSON.stringify(hits)),
    });
    for (const s of unique(hits.map((h) => h.status)))
      statuses[s] = (statuses[s] || 0) + entries(hits.filter((h) => h.status === s)).size;
    baselineDelta.retained += retained;
    baselineDelta.removed += old.size - retained;
    baselineDelta.added += direct.size - retained;
    creationEdges += result.edges.length;
    conditionalDepth += result.incomplete.depth;
    unresolvedCalls += result.incomplete.unresolved;
    for (const pin of refs.witnesses.filter((w) => w.project === p)) {
      const match = hits.filter(
        (h) =>
          h.instance === 'entry' &&
          h.entrySource === pin.source_sha256 &&
          h.writeSource === pin.source_sha256 &&
          h.entryLine === pin.entry_line &&
          h.writeLine === pin.write_line &&
          h.roleName === pin.slot
      );
      matrix.push({
        ...pin,
        statuses: unique(match.map((h) => h.status)),
        guarded_use: match[0]?.guardUse || null,
      });
    }
    for (const c of refs.controls.filter((x) => x.project === p)) {
      const rows = hits.filter(
        (h) =>
          h.entrySource === c.source_sha256 &&
          h.entryLine === c.entry_line &&
          h.roleName === c.slot &&
          (!c.writer_sha256 || h.writeSource === c.writer_sha256) &&
          (!c.write_line || h.writeLine === c.write_line) &&
          (!c.instance || h.instance === c.instance)
      );
      controls.push({ ...c, observed: unique(rows.map((h) => h.status)).sort() });
    }
  }
  matrix.sort((a, b) => a.mechanism - b.mechanism || a.entry_line - b.entry_line);
  const totals = {};
  for (const k of [
    'structural',
    'direct',
    'initial_review',
    'also_direct',
    'conditional',
    'upstream',
    'previous_direct',
  ])
    totals[k] = perProject.reduce((n, p) => n + p[k], 0);
  const selected = matrix.filter((x) => x.statuses.includes('review'));
  const output = {
    registry_version: manifest.registry_version,
    projects: projects.size,
    parsing,
    totals,
    baseline_delta: baselineDelta,
    previous_groups: previousGroups,
    entries_by_status: statuses,
    boundaries: {
      creation_sites: creationEdges,
      depth_limited: conditionalDepth,
      unresolved_calls: unresolvedCalls,
    },
    gt: {
      mechanisms: unique(selected.map((x) => x.mechanism)).length,
      entry_writes: selected.length,
      total_mechanisms: unique(matrix.map((x) => x.mechanism)).length,
      total_entry_writes: matrix.length,
    },
    controls,
    per_project: perProject,
    matrix,
  };
  return output;
}
function main() {
  const arg = process.argv[2] || '--check';
  assert(['--check', '--write'].includes(arg), 'Use --check or --write');
  const measured = scan(); // Labels and historical candidates are loaded only after enumeration completes.
  const refs = JSON.parse(pinned(manifest.evaluation_file, manifest.evaluation_sha256));
  const result = evaluate(measured, refs),
    file = path.join(__dirname, 'results.json');
  assert.equal(result.gt.mechanisms, 16);
  assert.equal(result.gt.entry_writes, 17);
  for (const control of result.controls)
    assert.deepEqual(control.observed, control.expected, control.name);
  const text = JSON.stringify(result, null, 2) + '\n';
  if (arg === '--check')
    assert.equal(sha(fs.readFileSync(file)), sha(text), 'Results changed on replay');
  else {
    const temp = file + '.' + process.pid + '.tmp';
    try {
      fs.writeFileSync(temp, text, { flag: 'wx' });
      fs.renameSync(temp, file);
    } finally {
      if (fs.existsSync(temp)) fs.unlinkSync(temp);
    }
  }
  console.log(
    JSON.stringify({
      projects: result.projects,
      totals: result.totals,
      gt: result.gt,
      delta: result.baseline_delta,
      boundaries: result.boundaries,
    })
  );
}
if (require.main === module) main();
module.exports = { scan, evaluate };
