'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { execFileSync } = require('node:child_process');
const { gunzipSync } = require('node:zlib');
const { ROOT, sha, segments, compiler, compileUnit } = require('../ast.cjs');
const { Projection } = require('../slice.cjs');
const { check } = require('../check.cjs');
const { inputs } = require('../run.cjs');
const m = require('./manifest.json');
const parent = path.resolve(__dirname, '..');
const caseDir = path.join(ROOT, m.case_root);

function bound(file, expected) {
  const bytes = fs.readFileSync(file);
  assert.equal(sha(bytes), expected, file);
  return bytes;
}

function checkBlob(bytes, expected) {
  const digest = createHash('sha1')
    .update('blob ' + bytes.length + '\0')
    .update(bytes)
    .digest('hex');
  assert.equal(digest, expected);
}

// Build both source collections in the same virtual filesystem. This comparison
// checks every ABI and executable byte, including the root's creation bytecode.
function buildProof() {
  const provenance = JSON.parse(
    bound(path.join(caseDir, m.compiler_sources_record), m.compiler_sources_sha256)
  );
  const root = provenance.root;
  const rootBytes = bound(path.join(caseDir, root.path), root.sha256);
  checkBlob(rootBytes, root.git_blob_sha1);
  const registered = { [root.upstream_path]: { content: rootBytes.toString() } };
  const upstream = { ...registered };
  for (const dep of provenance.dependencies) {
    const original = bound(path.join(ROOT, m.supplement, 'files', dep.upstream_path), dep.sha256);
    checkBlob(original, dep.git_blob_sha1);
    upstream[dep.upstream_path] = { content: original.toString() };
    const provider = dep.registered_provider;
    let content = bound(path.join(caseDir, provider.path), provider.file_sha256).toString();
    if (provider.kind === 'flattened_section') {
      const matches = segments(content).filter((s) => s.name === provider.section);
      assert.equal(matches.length, 1);
      const rawLines = content
        .split(/(?<=\n)/)
        .slice(provider.start_line - 1, provider.end_line)
        .join('');
      assert.equal(sha(rawLines), provider.section_sha256);
      content = matches[0].content;
    } else {
      assert.equal(provider.kind, 'file');
      assert.equal(content, original.toString());
    }
    registered[dep.upstream_path] = { content };
  }
  const solc = compiler(m.source_solc);
  function build(sources) {
    const output = JSON.parse(
      solc.compile(
        JSON.stringify({
          language: 'Solidity',
          sources,
          settings: {
            metadata: { appendCBOR: false, bytecodeHash: 'none' },
            outputSelection: {
              '*': { '*': ['abi', 'evm.bytecode.object', 'evm.deployedBytecode.object'] },
            },
          },
        })
      )
    );
    assert.deepEqual(
      (output.errors || []).filter((e) => e.severity === 'error'),
      []
    );
    return output.contracts;
  }
  const compiled = build(registered);
  assert.deepEqual(compiled, build(upstream));
  const contracts = Object.entries(compiled).flatMap(([source, defs]) =>
    Object.entries(defs).map(([name, c]) => ({
      source,
      name,
      abi_sha256: sha(JSON.stringify(c.abi)),
      creation_sha256: sha(Buffer.from(c.evm.bytecode.object, 'hex')),
      runtime_sha256: sha(Buffer.from(c.evm.deployedBytecode.object, 'hex')),
      runtime_bytes: c.evm.deployedBytecode.object.length / 2,
    }))
  );
  assert.ok(contracts.some((c) => c.source === root.upstream_path && c.runtime_bytes > 0));
  return { solc: solc.version(), metadata_appended: false, contracts };
}

function replay() {
  bound(path.join(parent, 'manifest.json'), m.parent_manifest_sha256);
  for (const [file, digest] of Object.entries(m.parent_code_sha256)) bound(path.join(parent, file), digest);
  const version = execFileSync('z3', ['-version'], { encoding: 'utf8' }).trim();
  assert.equal(version.split(' ')[2], m.smt_backend.z3);
  const registry = gunzipSync(bound(path.join(__dirname, m.registry_archive), m.registry_archive_sha256));
  assert.equal(sha(registry), m.registry_sha256);
  const snapshot = JSON.parse(registry);
  assert.equal(snapshot.registry_version, m.registry_version);
  const registered = snapshot.cases.find((c) => c.case_id === m.case_id).source_files;
  const { scope, rows } = inputs();
  const units = scope.units.filter((u) => u.project === m.project);
  for (const added of m.added_sources) {
    assert.equal(registered.find((s) => s.path === added.path)?.sha256, added.sha256);
    assert.equal(added.role, 'compilation_dependency');
    units.push({
      paths: [added.path],
      sha: added.sha256,
      project: m.project,
      cases: [m.case_id],
      revisions: [],
    });
  }
  assert.deepEqual(registered.map((s) => s.sha256).sort(), units.map((u) => u.sha).sort());
  const selected = rows.filter((r) => r.entry.project === m.project);
  assert.deepEqual(selected.map((r) => r.id).sort(), m.path_ids);
  const contexts = new Map();
  const paths = selected.map((r) => {
    const frames = r.witness.call_path;
    const spots = frames.map((f, i) => {
      const digest = f.source_sha256;
      if (!contexts.has(digest)) {
        const ctx = compileUnit(
          units.find((u) => u.sha === digest),
          units
        );
        assert.equal(ctx.error, undefined, ctx.detail);
        assert.equal(ctx.version, m.source_solc);
        contexts.set(digest, ctx);
      }
      return contexts.get(digest).locate(f, i === frames.length - 1);
    });
    assert.equal(spots[0].ctx.sha, r.entry.source_sha256);
    assert.equal(spots[0].frame.declaration, r.entry.declaration);
    assert.equal(spots[0].frame.function, r.entry.signature);
    const slice = new Projection().path(spots);
    const { z3_ms, ...verdict } = check(slice, m.budget);
    return { id: r.id, signature: r.entry.signature, slice, ...verdict };
  });
  const old = JSON.parse(
    gunzipSync(bound(path.join(parent, 'run-3/results.json.gz'), m.parent_results_sha256))
  );
  const byId = new Map(old.paths.map((r) => [r.id, r]));
  for (const r of paths) {
    const prev = byId.get(r.id);
    r.before = { status: prev.status, reason: prev.reason, queries: prev.queries };
  }
  const current = new Map(paths.map((r) => [r.id, r]));
  const combined = { infeasible: 0, locally_consistent: 0, unknown: 0 };
  const unknownReasons = {};
  for (const prev of old.paths) {
    const r = current.get(prev.id) || prev;
    combined[r.status]++;
    if (r.status === 'unknown') unknownReasons[r.reason] = (unknownReasons[r.reason] || 0) + 1;
  }
  return {
    registry_version: m.registry_version,
    project: m.project,
    z3: version,
    paths,
    compilation: buildProof(),
    reused_paths: old.paths.length - paths.length,
    combined,
    unknown_reasons: unknownReasons,
  };
}

const flag = process.argv[2];
if (process.argv.length !== 3 || !['--write', '--check'].includes(flag))
  throw Error('Use --write or --check');
const result = replay();
const output = path.join(__dirname, 'results.json');
if (flag === '--write') fs.writeFileSync(output, JSON.stringify(result, null, 2) + '\n', { flag: 'wx' });
else assert.deepEqual(result, JSON.parse(fs.readFileSync(output)));
console.log(
  JSON.stringify({
    paths: result.paths.map((r) => [r.signature, r.status, r.reason, r.queries]),
    compiled_declarations: result.compilation.contracts.length,
    retained_history: result.reused_paths,
    combined: result.combined,
    unknown_reasons: result.unknown_reasons,
  })
);
