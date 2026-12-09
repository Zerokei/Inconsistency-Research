'use strict';
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { sha, compiler, selectVersion, span } = require('../73-smt-path-feasibility/ast.cjs');
const manifest = require('./manifest.json');
const root = path.resolve(__dirname, '../..');
const readLocal = (file) => fs.readFileSync(path.resolve(__dirname, file));
function pinned(file, digest) {
  const bytes = readLocal(file);
  assert.equal(sha(bytes), digest, file);
  return bytes;
}
function scope() {
  const frozen = JSON.parse(pinned(manifest.scope, manifest.scope_sha256));
  assert.equal(sha(zlib.gunzipSync(readLocal(manifest.registry))), manifest.registry_sha256);
  assert.equal(frozen.registry_sha256, manifest.registry_sha256);
  assert.equal(frozen.registry_version, manifest.registry_version);
  assert.equal(frozen.projects.length, manifest.projects);
  assert.equal(frozen.units.length, manifest.units);
  return frozen;
}
const pins = new Map(
  JSON.parse(pinned(manifest.compiler_pins, manifest.compiler_pins_sha256)).units.map((u) => [
    u.sha,
    u,
  ])
);
function compile(version, source, parseOnly = false, file = 'Unit.sol') {
  const solc =
    version === '0.8.1'
      ? require('../17-generic-expansion-validation/environment/solcjs-exact/0.8.1')
      : compiler(version);
  const request = JSON.stringify({
    language: 'Solidity',
    sources: { [file]: { content: source } },
    settings: {
      ...(parseOnly ? { stopAfter: 'parsing' } : {}),
      outputSelection: { '*': { '': ['ast'] } },
    },
  });
  const imports = () => (parseOnly ? { contents: '' } : { error: 'Missing registered source' });
  const raw = solc.compileStandardWrapper
    ? solc.compileStandardWrapper(request, imports)
    : solc.compile(request, { import: imports });
  const output = JSON.parse(raw);
  if (output.errors?.some((error) => error.severity === 'error')) return null;
  return output.sources?.[file]?.ast || null;
}
function sourceUnit(unit, raw, tree, mode) {
  const starts = [0];
  for (let i = 0; i < raw.length; i++) if (raw[i] === 10) starts.push(i + 1);
  function lineAt(node) {
    const off = span(node)[0];
    let lo = 0,
      hi = starts.length;
    while (lo < hi) {
      const mid = (lo + hi) >>> 1;
      if (starts[mid] <= off) lo = mid + 1;
      else hi = mid;
    }
    return lo;
  }
  return {
    ...unit,
    tree,
    mode,
    lineAt,
    text: (n) => {
      const [a, b] = span(n);
      return raw.subarray(a, b).toString('utf8');
    },
  };
}
function pinnedTree(pin, raw, cacheDir) {
  let bytes;
  if (cacheDir && fs.existsSync(path.join(cacheDir, pin.sha + '.json')))
    bytes = fs.readFileSync(path.join(cacheDir, pin.sha + '.json'));
  else
    bytes = execFileSync(process.execPath, [__filename, '--pinned', pin.version], {
      input: raw,
      maxBuffer: 128 * 1024 * 1024,
    });
  assert.equal(sha(bytes), pin.ast_sha256, 'Frozen compiler AST ' + pin.sha);
  return JSON.parse(bytes);
}
function prepare(unit, cacheDir) {
  const raw = fs.readFileSync(path.join(root, unit.paths[0]));
  assert.equal(sha(raw), unit.sha);
  for (const alias of unit.paths.slice(1))
    assert.equal(sha(fs.readFileSync(path.join(root, alias))), unit.sha);
  const src = raw.toString('utf8'),
    lines = src.match(/[^\n]*\n|[^\n]+$/g) || [];
  for (const s of unit.dependency_only)
    assert.equal(sha(lines.slice(s.start_line - 1, s.end_line).join('')), s.sha256);
  const pin = pins.get(unit.sha);
  if (pin) return sourceUnit(unit, raw, pinnedTree(pin, raw, cacheDir), 'pinned_typed');
  const v = selectVersion(src);
  if (v) {
    const tree = compile(v, src);
    if (tree) return sourceUnit(unit, raw, tree, 'typed');
    if (Number(v.split('.')[1]) >= 7) {
      const parsed = compile(v, src, true);
      if (parsed) return sourceUnit(unit, raw, parsed, 'syntax');
    }
  }
  const masked = src.replace(/^\s*pragma\s+solidity\s+[^;]+;/gm, (part) =>
    part.replace(/[^\r\n]/g, ' ')
  );
  for (const parser of ['0.7.6', '0.8.25']) {
    const tree = compile(parser, masked, true);
    if (tree) return sourceUnit(unit, raw, tree, 'syntax_compatible');
  }
  throw Error('No syntax tree for registered source ' + unit.paths[0]);
}
if (require.main === module && process.argv[2] === '--pinned') {
  const tree = compile(process.argv[3], fs.readFileSync(0, 'utf8'), false, 'Input.sol');
  assert(tree);
  // Match the frozen compact, ASCII-escaped JSON serialization from experiment 67.
  process.stdout.write(
    JSON.stringify(tree).replace(
      /[\u007f-\uffff]/g,
      (ch) => '\\u' + ch.charCodeAt(0).toString(16).padStart(4, '0')
    )
  );
}
module.exports = { scope, prepare, compile, sourceUnit, manifest, root, pinned };
