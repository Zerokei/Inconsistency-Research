'use strict';

const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const { execFileSync } = require('node:child_process');
const { sha, compiler, compileUnit } = require('./ast.cjs');
const { Projection } = require('./slice.cjs');
const { check } = require('./check.cjs');

const manifest = require('./manifest.json'),
  base = path.resolve(__dirname, manifest.upstream);
const round = (n) => Math.round(n * 1000) / 1000;
function frozen(file, hash) {
  const raw = fs.readFileSync(path.join(base, file));
  if (sha(raw) !== hash) throw Error('Frozen input changed: ' + file);
  return raw;
}
function inputs() {
  const scope = JSON.parse(frozen('scope.json', manifest.scope_sha256));
  const archive = frozen('registry-204.json.gz', manifest.registry_archive_sha256);
  if (
    sha(zlib.gunzipSync(archive)) !== manifest.registry_sha256 ||
    scope.registry_sha256 !== manifest.registry_sha256
  )
    throw Error('Registry mismatch');
  const rows = JSON.parse(zlib.gunzipSync(frozen('paths.json.gz', manifest.paths_sha256))).filter((r) =>
    r.policies.includes(manifest.policy)
  );
  if (
    scope.projects.length !== manifest.projects ||
    rows.length !== manifest.paths ||
    new Set(rows.map((r) => r.id)).size !== manifest.paths ||
    new Set(rows.map((r) => r.entry.candidate_key)).size !== manifest.entries
  )
    throw Error('Frozen denominator mismatch');
  return { scope, rows };
}
function run(destination) {
  const clock = performance.now();
  if (fs.existsSync(destination)) throw Error('Output directory exists. Use a fresh destination.');
  const { scope, rows } = inputs();
  const solverVersion = execFileSync('z3', ['-version'], { encoding: 'utf8' }).trim();
  if (!solverVersion.startsWith('Z3 version ' + manifest.runtime.z3 + ' '))
    throw Error('Unexpected Z3: ' + solverVersion);
  const version = compiler(manifest.runtime.backend_solc).version();
  const startup_ms = performance.now() - clock;
  const results = [],
    timings = [];
  for (const project of scope.projects) {
    const group = rows.filter((r) => r.entry.project === project);
    const tm = {
      project,
      entries: new Set(group.map((r) => r.entry.candidate_key)).size,
      paths: group.length,
      frontend_ms: 0,
      extract_ms: 0,
      check_ms: 0,
      z3_ms: 0,
      total_ms: 0,
    };
    timings.push(tm);
    if (!group.length) continue;
    const start = performance.now();
    const units = scope.units.filter((u) => u.project === project);
    const unitsUsed = new Set(group.flatMap((r) => r.witness.call_path.map((f) => f.source_sha256)));
    const sources = new Map();
    for (const digest of unitsUsed) {
      const u = units.find((x) => x.sha === digest);
      if (!u) throw Error('Frame outside frozen project');
      sources.set(digest, compileUnit(u, units));
    }
    tm.frontend_ms = performance.now() - start;
    for (const r of group) {
      const began = performance.now();
      const frames = r.witness.call_path;
      const row = {
        id: r.id,
        project,
        entry: r.entry.candidate_key,
        signature: r.entry.signature,
        conditional_bindings: frames.flatMap((f) =>
          f.dispatch
            ? [
                {
                  sha: f.source_sha256,
                  line: f.line,
                  receiver: f.dispatch.receiver,
                  implementation: f.dispatch.implementation_source,
                  binding: f.dispatch.binding,
                },
              ]
            : []
        ),
        compilers: Object.fromEntries(
          frames.map((f) => [f.source_sha256, sources.get(f.source_sha256).version])
        ),
        slice: null,
        status: 'unknown',
        reason: null,
        queries: 0,
        z3_ms: 0,
        extract_ms: 0,
        check_ms: 0,
      };
      const bad = frames.map((f) => sources.get(f.source_sha256)).find((s) => s.error);
      if (bad) {
        row.reason = bad.error;
        row.detail = bad.detail;
      } else {
        try {
          const locations = frames.map((f, i) =>
            sources.get(f.source_sha256).locate(f, i === frames.length - 1)
          );
          if (
            locations[0].ctx.sha !== r.entry.source_sha256 ||
            locations[0].frame.declaration !== r.entry.declaration ||
            locations[0].frame.function !== r.entry.signature
          )
            throw Error('unresolved_entry');
          row.slice = new Projection().path(locations);
        } catch (e) {
          if (!/^(?:unmapped|unresolved|source_(?:function|callsite)_unresolved)/.test(e.message)) throw e;
          row.reason = e.message;
        }
      }
      row.extract_ms = performance.now() - began;
      if (row.slice) {
        const checkStart = performance.now();
        Object.assign(row, check(row.slice, manifest.budget));
        row.check_ms = performance.now() - checkStart;
      }
      for (const k of ['extract_ms', 'check_ms', 'z3_ms']) {
        tm[k] += row[k];
        row[k] = round(row[k]);
      }
      results.push(row);
    }
    tm.total_ms = performance.now() - start;
    for (const k of Object.keys(tm).filter((k) => k.endsWith('_ms'))) tm[k] = round(tm[k]);
    console.log(project + ': ' + group.length + ' paths, ' + Math.round(tm.total_ms) + ' ms');
  }
  const result = {
    experiment: 73,
    registry_version: scope.registry_version,
    policy: manifest.policy,
    solver_version: solverVersion,
    backend_version: version,
    node: process.version,
    manifest_sha256: sha(fs.readFileSync(path.join(__dirname, 'manifest.json'))),
    code_sha256: Object.fromEntries(
      ['ast.cjs', 'slice.cjs', 'check.cjs', 'run.cjs'].map((f) => [
        f,
        sha(fs.readFileSync(path.join(__dirname, f))),
      ])
    ),
    startup_ms: round(startup_ms),
    wall_ms: round(performance.now() - clock),
    projects: timings,
    paths: results,
  };
  fs.mkdirSync(destination, { recursive: true });
  fs.writeFileSync(
    path.join(destination, 'results.json.gz'),
    zlib.gzipSync(JSON.stringify(result), { level: 9 }),
    { flag: 'wx' }
  );
}
if (require.main === module) {
  if (process.argv.length !== 3) {
    console.error('Usage: node run.cjs NEW_OUTPUT_DIRECTORY');
    process.exit(2);
  }
  run(path.resolve(process.argv[2]));
}
module.exports = { inputs };
