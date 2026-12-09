'use strict';
const fs = require('node:fs'),
  path = require('node:path'),
  assert = require('node:assert/strict');
const { scope, prepare } = require('../75-authority-slot-writes/source.cjs');
const { sha } = require('../73-smt-path-feasibility/ast.cjs');
const { analyze } = require('./detector.cjs');
const m = require('./manifest.json');
const s = scope(),
  entries = new Map(),
  modes = {};
assert.equal(
  sha(fs.readFileSync(path.join(__dirname, m.scope))),
  m.scope_sha256,
);
assert.equal(s.registry_sha256, m.registry_sha256);
for (const u of s.units) {
  const src = prepare(u, process.env.AUTHORITY_AST_CACHE);
  modes[src.mode] = (modes[src.mode] || 0) + 1;
  for (const { implementation, ...e } of analyze(src)) {
    const id = sha([u.project, e.contract, implementation].join('\n'));
    const where = { sha: u.sha, line: e.line };
    if (entries.has(id)) {
      entries.get(id).copies.push(where);
      continue;
    }
    const open = e.calls.filter((c) => !c.gated);
    const links = [
      ...new Set(open.flatMap((c) => c.evidence.map((x) => x.link))),
    ].sort();
    entries.set(id, {
      id,
      project: u.project,
      sha: u.sha,
      ...e,
      links,
      copies: [where],
    });
  }
}
const rows = [...entries.values()];
const counts = (rows) => ({
  wide: rows.length,
  focus: rows.filter((r) => r.links.length).length,
  dependent: rows.filter((r) => r.links.some((s) => s !== 'sequence')).length,
});
const project = s.projects.map((p) => ({
  project: p,
  ...counts(rows.filter((r) => r.project === p)),
}));
const sample = (rows, n) =>
  rows
    .map((r) => [sha('identity77/v1' + r.id), r.id])
    .sort()
    .slice(0, n)
    .map((r) => r[1]);
const data = {
  summary: counts(rows),
  modes,
  project,
  sample: {
    focus: sample(
      rows.filter((r) => r.links.length),
      24,
    ),
    wide_only: sample(
      rows.filter((r) => !r.links.length),
      8,
    ),
  },
  entries: rows,
};
const file = path.join(__dirname, 'results.json'),
  raw = JSON.stringify(data, null, 1) + '\n';
if (process.argv.includes('--check'))
  assert.equal(sha(raw), sha(fs.readFileSync(file)));
else if (process.argv.includes('--write'))
  fs.writeFileSync(file, raw, { flag: 'wx' });
else
  throw Error(
    'Use --check for read-only reproduction or --write for first build',
  );
console.log(
  JSON.stringify({
    summary: data.summary,
    modes,
    projects: project.length,
    sha: sha(raw),
  }),
);
