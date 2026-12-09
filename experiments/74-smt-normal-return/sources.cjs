'use strict';

const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { gunzipSync } = require('node:zlib');
const { ROOT, sha, compileUnit, segments, span } = require('../73-smt-path-feasibility/ast.cjs');
const { inputs } = require('../73-smt-path-feasibility/run.cjs');
const supplement = require('../73-smt-path-feasibility/centrifuge-imports/manifest.json');

class Gap extends Error {}

function bound(file, digest) {
  const bytes = fs.readFileSync(file);
  assert.equal(sha(bytes), digest, 'Frozen file changed: ' + file);
  return bytes;
}

function frozenInputs() {
  const { scope, rows } = inputs();
  const archive = path.join(__dirname, '../73-smt-path-feasibility/centrifuge-imports', supplement.registry_archive);
  const bytes = gunzipSync(bound(archive, supplement.registry_archive_sha256));
  assert.equal(sha(bytes), supplement.registry_sha256);
  const registry = JSON.parse(bytes);
  assert.equal(registry.registry_version, supplement.registry_version);
  const registered = registry.cases.find((c) => c.case_id === supplement.case_id);
  for (const addition of supplement.added_sources) {
    assert.equal(addition.role, 'compilation_dependency');
    assert.equal(registered.source_files.find((s) => s.path === addition.path)?.sha256, addition.sha256);
    scope.units.push({ paths: [addition.path], sha: addition.sha256, project: supplement.project,
      cases: [supplement.case_id], revisions: [], dependency_only: true });
  }
  return { scope, rows };
}

function canonical(p) {
  return path.posix.normalize(p).replace(/^(?:lib|node_modules)\//, '').replace(/^([^/]+)\/src\//, '$1/');
}

// solc offsets in an imported source unit start at zero. Map them back to the
// actual registered file, including the offset of a section in a flattened file.
function compile(unit, units) {
  const ctx = compileUnit(unit, units);
  if (ctx.error) return ctx;
  const sourceUnits = [...ctx.byId.values()].filter((n) => n.nodeType === 'SourceUnit');
  const fileId = (n) => Number(n.src.split(':')[2]);
  const root = sourceUnits.find((u) => u.nodes.some((n) => ctx.contracts.includes(n)));
  if (!root) throw Error('Missing root source unit');
  const files = new Map([[fileId(root), { raw: ctx.raw, sha: unit.sha, offset: 0 }]]);
  let providers;
  function origin(n) {
    const id = fileId(n);
    if (files.has(id)) return files.get(id);
    if (!providers) {
      providers = [];
      for (const u of units.filter((v) => v.project === unit.project &&
        (v.cases.some((c) => unit.cases.includes(c)) || v.revisions.some((r) => unit.revisions.includes(r))))) {
        const raw = bound(path.join(ROOT, u.paths[0]), u.sha);
        const text = raw.toString();
        providers.push({ name: canonical(u.paths[0].split('/buggy/').at(-1)), raw, sha: u.sha, offset: 0 });
        for (const part of segments(text)) {
          const at = text.indexOf(part.content);
          if (at < 0 || at !== text.lastIndexOf(part.content)) continue;
          providers.push({ name: canonical(part.name), raw, sha: u.sha, offset: Buffer.byteLength(text.slice(0, at)) });
        }
      }
    }
    const virtual = sourceUnits.find((u) => fileId(u) === id);
    if (!virtual) throw new Gap('missing_source_origin');
    const name = canonical(virtual.absolutePath);
    const options = providers.filter((p) => p.name === name || p.name.endsWith('/' + name) || name.endsWith('/' + p.name));
    if (new Set(options.map((p) => p.sha + ':' + p.offset)).size !== 1) throw new Gap('ambiguous_source_origin');
    files.set(id, options[0]);
    return options[0];
  }
  ctx.ref = (n) => {
    const p = origin(n), [a, b] = span(n), byte = a + p.offset;
    return { sha: p.sha, byte, length: b - a, line: p.raw.subarray(0, byte).toString().split('\n').length };
  };
  ctx.literal = (n) => {
    const p = origin(n), [a, b] = span(n);
    return p.raw.subarray(p.offset + a, p.offset + b).toString();
  };
  return ctx;
}

module.exports = { Gap, bound, compile, frozenInputs };
