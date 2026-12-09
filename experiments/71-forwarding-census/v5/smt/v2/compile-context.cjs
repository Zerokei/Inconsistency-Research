'use strict';

const path = require('node:path');
const assert = require('node:assert/strict');
const { ROOT, Source, compiler, walk, span, sha } = require('../../../../73-smt-path-feasibility/ast.cjs');
const { bound, compile } = require('../../../../74-smt-normal-return/sources.cjs');

function loadContexts(manifest) {
  const { index, index_sha256, roots } = manifest.compilation_contexts;
  const artifact = JSON.parse(bound(path.join(ROOT, index), index_sha256));
  const contexts = new Map();
  for (const id of roots) {
    const matches = artifact.contexts.filter((c) => c.neutral_key === id);
    assert.equal(matches.length, 1);
    const [ctx] = matches;
    assert.ok(!ctx.provisional_root_only);
    assert.equal(ctx.files.find((f) => f.path === ctx.entrypoint)?.sha256, ctx.registered_sha256);
    assert.ok(!contexts.has(ctx.registered_sha256));
    contexts.set(ctx.registered_sha256, { ...ctx, companions: manifest.compilation_contexts.companions[id] || [] });
  }
  return contexts;
}

function compileContext(unit, units, contexts) {
  const overlay = contexts.get(unit.sha);
  if (!overlay) return compile(unit, units);
  assert.ok(unit.paths.includes(overlay.registered_path_host_only));
  const root = bound(path.join(ROOT, overlay.registered_path_host_only), unit.sha);
  const dir = path.join(ROOT, overlay.source_dir);
  const files = new Map(overlay.files.map((f) => [f.path, f.sha256]));
  assert.equal(files.size, overlay.files.length);
  const supplied = new Map();
  function source(name) {
    assert.equal(path.posix.normalize(name), name);
    assert.ok(!path.isAbsolute(name) && !name.startsWith('../'));
    const digest = files.get(name);
    if (!digest) return null;
    if (!supplied.has(name)) {
      const raw = bound(path.join(dir, name), digest);
      supplied.set(name, { raw, digest });
    }
    return supplied.get(name).raw;
  }
  assert.deepEqual(source(overlay.entrypoint), root);
  const version = overlay.compiler.candidate;
  const solc = compiler(version);
  const entrypoints = [overlay.entrypoint, ...overlay.companions];
  const input = {
    language: 'Solidity', sources: Object.fromEntries(entrypoints.map((name) => {
      const raw = source(name);
      assert.ok(raw, 'Unregistered companion source');
      return [name, { content: raw.toString() }];
    })),
    settings: { ...(overlay.compiler_settings || {}), remappings: overlay.remappings,
      outputSelection: { '*': { '': ['ast'] } } },
  };
  const result = JSON.parse(solc.compile(JSON.stringify(input), {
    import(name) {
      const contents = source(name);
      return contents ? { contents: contents.toString() } : { error: 'Unregistered exact import ' + name };
    },
  }));
  const errors = (result.errors || []).filter((e) => e.severity === 'error');
  const ast = result.sources?.[overlay.entrypoint]?.ast;
  if (!ast || errors.length) return { error: 'source_frontend', version,
    detail: errors.map((e) => e.message.split('\n')[0]).slice(0, 4).join(' | ') || 'No AST' };
  const ctx = new Source(root.toString(), ast, unit.sha, version);
  const origins = new Map();
  for (const [name, description] of Object.entries(result.sources)) {
    assert.ok(supplied.has(name), 'AST from unregistered import');
    assert.ok(description.ast);
    const origin = supplied.get(name);
    assert.equal(sha(origin.raw), origin.digest);
    origins.set(description.id, origin);
    if (name !== overlay.entrypoint) for (const n of walk(description.ast)) ctx.byId.set(n.id, n);
  }
  const origin = (n) => {
    const physical = origins.get(Number(n.src.split(':')[2]));
    assert.ok(physical, 'AST has no bound source origin');
    return physical;
  };
  ctx.literal = (n) => {
    const [a, b] = span(n);
    return origin(n).raw.subarray(a, b).toString();
  };
  ctx.ref = (n) => {
    const [a, b] = span(n);
    const { raw, digest } = origin(n);
    return { sha: digest, byte: a, length: b - a, line: raw.subarray(0, a).toString().split('\n').length };
  };
  ctx.compilationContext = {
    root: unit.sha, neutral_key: overlay.neutral_key, entrypoint: overlay.entrypoint, compiler: solc.version(),
    companions: overlay.companions,
    files: [...supplied].sort(([a], [b]) => a.localeCompare(b)).map(([name, p]) => ({ path: name, sha256: p.digest })),
  };
  return ctx;
}

module.exports = { loadContexts, compileContext };
