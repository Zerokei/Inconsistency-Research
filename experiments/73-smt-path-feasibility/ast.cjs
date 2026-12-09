'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');

const ROOT = path.resolve(__dirname, '../..');
const packages = ['16-gt-evidence-sufficiency-audit', '17-generic-expansion-validation'].map((dir) =>
  path.join(ROOT, 'experiments', dir, 'environment/solcjs/node_modules')
);
const semver = require(path.join(packages[0], 'semver'));
const sha = (data) => createHash('sha256').update(data).digest('hex');
const nodes = (n) =>
  Object.values(n)
    .flat()
    .filter((c) => c && typeof c === 'object' && c.nodeType);
function* walk(n) {
  if (!n?.nodeType) return;
  yield n;
  for (const c of nodes(n)) yield* walk(c);
}
function span(n) {
  const [start, length] = n.src.split(':').map(Number);
  return [start, start + length];
}
function inside(n, pos) {
  const [a, b] = span(n);
  return a <= pos && pos < b;
}
function callable(call) {
  const expr = call.expression;
  return expr.nodeType === 'FunctionCallOptions' ? expr.expression : expr;
}

const compilers = new Map();
for (const dir of packages) {
  for (const name of fs.readdirSync(dir)) {
    const m = /^solc-(\d+)-(\d+)-(\d+)(-exact)?$/.exec(name);
    if (!m) continue;
    const v = m.slice(1, 4).join('.');
    if (!compilers.has(v) || m[4]) compilers.set(v, path.join(dir, name));
  }
}
function compiler(v) {
  const dir = compilers.get(v);
  if (!dir) throw Error('No local compiler ' + v);
  const solc = require(dir);
  if (solc.version().split('+')[0] !== v) throw Error('Compiler version mismatch for ' + v);
  return solc;
}
function selectVersion(text) {
  const ranges = [...text.matchAll(/^\s*pragma\s+solidity\s+([^;]+);/gm)].map((m) => m[1].trim());
  if (!ranges.length) return null;
  return [...compilers.keys()]
    .sort(semver.rcompare)
    .find((v) => ranges.every((r) => semver.satisfies(v, r)));
}

function unitName(p) {
  return p.split('/buggy/').at(-1);
}
function segments(text) {
  const starts = [];
  // NatSpec author links may themselves end in "Contract.sol)". Only ordinary
  // line comments with relative file paths delimit frozen source sections.
  for (const m of text.matchAll(
    /^[ \t]*\/\/(?!\/)[ \t]*(?:File:[ \t]*)?([\w@.+~-][\w@./+~-]*\.sol)[ \t]*\r?$|^[ \t]*\/\/(?!\/)[^\n]*\(([\w@.+~-][\w@./+~-]*\.sol)\)[ \t]*\r?$/gm
  )) {
    starts.push({ name: m[1] || m[2], start: m.index, body: m.index + m[0].length });
  }
  return starts.map((s, i) => ({ name: s.name, content: text.slice(s.body, starts[i + 1]?.start) }));
}
function canonical(p) {
  return path.posix
    .normalize(p)
    .replace(/^(?:lib|node_modules)\//, '')
    .replace(/^([^/]+)\/src\//, '$1/');
}
function matchName(a, b) {
  a = canonical(a);
  b = canonical(b);
  return a === b || a.endsWith('/' + b) || b.endsWith('/' + a);
}
function loadText(u) {
  const data = fs.readFileSync(path.join(ROOT, u.paths[0]));
  if (sha(data) !== u.sha) throw Error('Frozen source digest mismatch: ' + u.paths[0]);
  return data.toString('utf8');
}
function sameBundle(a, b) {
  return (
    a.project === b.project &&
    (a.cases.some((x) => b.cases.includes(x)) || a.revisions.some((x) => b.revisions.includes(x)))
  );
}
function bundleKeys(u) {
  return [...u.cases.map((c) => 'case:' + c), ...u.revisions.map((r) => 'revision:' + r)];
}

// Only registered units and explicitly marked original file sections can satisfy an
// import. Ambiguity or a missing transitive dependency remains a front-end failure.
function compileUnit(unit, projectUnits) {
  const source = loadText(unit);
  const version = selectVersion(source);
  if (!version)
    return { error: 'compiler_unavailable', detail: 'No compatible local compiler', version: null };
  const filename = unitName(unit.paths[0]);
  let provides;
  let groups = new Set(bundleKeys(unit));
  const imports = (name) => {
    if (!provides) {
      provides = [];
      for (const u of projectUnits.filter((x) => sameBundle(x, unit))) {
        const s = u.sha === unit.sha ? source : loadText(u);
        provides.push({ name: unitName(u.paths[0]), content: s, unit: u });
        provides.push(...segments(s).map((part) => ({ ...part, unit: u })));
      }
    }
    const origins = provides.filter(
      (x) => matchName(x.name, name) && bundleKeys(x.unit).some((g) => groups.has(g))
    );
    const matches = new Set(origins.map((x) => x.content));
    if (matches.size !== 1) return { error: 'Missing or ambiguous frozen import ' + name };
    const possible = new Set(origins.flatMap((x) => bundleKeys(x.unit)));
    groups = new Set([...groups].filter((g) => possible.has(g)));
    return { contents: [...matches][0] };
  };
  const input = {
    language: 'Solidity',
    sources: { [filename]: { content: source } },
    settings: { outputSelection: { '*': { '': ['ast'] } } },
  };
  const solc = compiler(version);
  const result = JSON.parse(solc.compile(JSON.stringify(input), { import: imports }));
  const errors = (result.errors || []).filter((e) => e.severity === 'error');
  const ast = result.sources?.[filename]?.ast;
  if (errors.length || !ast)
    return {
      error: 'source_frontend',
      version,
      detail:
        errors
          .map((e) => e.message.split('\n')[0])
          .slice(0, 4)
          .join(' | ') || 'No AST',
    };
  const ctx = new Source(source, ast, unit.sha, version);
  // Imported declaration IDs are needed for type identity, but imported functions
  // cannot substitute for a frame whose frozen source hash is different.
  for (const [key, v] of Object.entries(result.sources))
    if (key !== filename && v.ast) {
      for (const n of walk(v.ast)) ctx.byId.set(n.id, n);
    }
  return ctx;
}

class Source {
  constructor(text, ast, digest, version) {
    this.text = text;
    this.raw = Buffer.from(text);
    this.sha = digest;
    this.version = version;
    this.byId = new Map([...walk(ast)].map((n) => [n.id, n]));
    this.contracts = ast.nodes.filter((n) => n.nodeType === 'ContractDefinition');
    this.spots = new Map();
    this.characters = Array.from(text);
    this.byteOffsets = new Map();
  }
  byteOffset(index) {
    if (!this.byteOffsets.has(index))
      this.byteOffsets.set(index, Buffer.byteLength(this.characters.slice(0, index).join('')));
    return this.byteOffsets.get(index);
  }
  literal(n) {
    const [a, b] = span(n);
    return this.raw.subarray(a, b).toString('utf8');
  }
  ref(n) {
    const [a, b] = span(n);
    return {
      sha: this.sha,
      byte: a,
      length: b - a,
      line: this.raw.subarray(0, a).toString('utf8').split('\n').length,
    };
  }
  locate(frame, terminal) {
    const cacheKey = [frame.start_offset, frame.declaration, frame.function, terminal].join('|');
    if (this.spots.has(cacheKey)) return { ...this.spots.get(cacheKey), frame };
    const pos = this.byteOffset(frame.start_offset),
      name = frame.function.split('(')[0];
    const owner = this.contracts.find((n) => n.name === frame.declaration && inside(n, pos));
    const func = owner?.nodes.find(
      (n) => n.nodeType === 'FunctionDefinition' && n.name === name && inside(n, pos)
    );
    if (!func?.body) throw Error('source_function_unresolved');
    const matches = [];
    for (const n of walk(func.body)) {
      if (n.nodeType !== 'FunctionCall' || !inside(n, pos)) continue;
      const head = callable(n);
      const member = head.memberName || head.name;
      if (!member || (terminal && member !== 'call')) continue;
      const [a, b] = span(head);
      const marker =
        head.nodeType === 'Identifier'
          ? a
          : head.memberLocation
            ? Number(head.memberLocation.split(':')[0])
            : b - Buffer.byteLength(member);
      if (
        marker === pos &&
        this.raw.subarray(marker, marker + Buffer.byteLength(member)).toString() === member
      )
        matches.push(n);
    }
    if (matches.length !== 1) throw Error('source_callsite_unresolved');
    const spot = { ctx: this, owner, func, site: matches[0], pos };
    this.spots.set(cacheKey, spot);
    return { ...spot, frame };
  }
}
module.exports = {
  ROOT,
  sha,
  walk,
  nodes,
  span,
  inside,
  callable,
  compiler,
  compileUnit,
  Source,
  selectVersion,
  segments,
};
