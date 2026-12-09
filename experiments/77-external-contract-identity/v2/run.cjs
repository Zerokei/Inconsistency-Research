'use strict';
const fs = require('node:fs'),
  path = require('node:path'),
  assert = require('node:assert/strict');
const { scope, prepare } = require('../../75-authority-slot-writes/source.cjs');
const { sha } = require('../../73-smt-path-feasibility/ast.cjs');
const { analyze: local } = require('../detector.cjs'),
  { analyze: flows } = require('./flows.cjs');
const frozen = require('./manifest.json'),
  baseBytes = fs.readFileSync(path.join(__dirname, '../results.json'));
assert.equal(sha(baseBytes), frozen.baseline_sha256);
const fixed = scope();
assert.equal(
  sha(fs.readFileSync(path.join(__dirname, frozen.scope))),
  frozen.scope_sha256,
);
assert.equal(fixed.registry_sha256, frozen.registry_sha256);
const key = (project, contract, impl) =>
  sha([project, contract, impl].join('\n'));
const baselineRows = new Map(
  JSON.parse(baseBytes).entries.map((e) => [e.id, e]),
);
const base = new Set(
  [...baselineRows.values()].filter((e) => e.links.length).map((e) => e.id),
);
const recovered = new Set(),
  extra = new Map(),
  modes = {},
  stats = {};
const perProject = [];
for (const project of fixed.projects) {
  const ids = new Set(),
    selected = new Set();
  for (const u of fixed.units.filter((u) => u.project === project)) {
    const src = prepare(u, process.env.AUTHORITY_AST_CACHE);
    modes[src.mode] = (modes[src.mode] || 0) + 1;
    for (const r of local(src)) {
      // Preserve v1's first-copy policy even when two flattened copies have different surroundings.
      const id = key(project, r.contract, r.implementation);
      if (ids.has(id)) continue;
      ids.add(id);
      assert.deepEqual(
        r.calls,
        baselineRows.get(id)?.calls,
        'v1 evidence changed: ' + id,
      );
      if (r.calls.some((c) => !c.gated && c.evidence.length)) {
        selected.add(id);
        recovered.add(id);
      }
    }
    const result = flows(src);
    for (const [k, n] of Object.entries(result.stats))
      stats[k] = (stats[k] || 0) + n;
    for (const r of result.entries) {
      const id = key(project, r.contract, r.idSource);
      if (!extra.has(id))
        extra.set(id, {
          id,
          project,
          contract: r.contract,
          entry: r.entry,
          copies: [],
        });
      extra.get(id).copies.push({ sha: u.sha, line: r.line, traces: r.traces });
    }
  }
  const expanded = [...extra.values()].filter((r) => r.project === project);
  perProject.push({
    project,
    v1: selected.size,
    withExpansion: new Set([...selected, ...expanded.map((r) => r.id)]).size,
    expanded: expanded.length,
  });
}
assert.deepEqual(recovered, base);
const data = {
  v1: base.size,
  v2: new Set([...recovered, ...extra.keys()]).size,
  expanded: extra.size,
  modes,
  stats,
  perProject,
  evidence: [...extra.values()],
};
const raw = JSON.stringify(data, null, 1) + '\n',
  file = path.join(__dirname, 'results.json');
if (process.argv.includes('--check'))
  assert.equal(sha(fs.readFileSync(file)), sha(raw));
else if (process.argv.includes('--write'))
  fs.writeFileSync(file, raw, { flag: 'wx' });
else throw Error('Specify --check or --write (new file only)');
console.log(data.v1, data.v2, data.expanded, modes, stats, sha(raw));
