'use strict';

const path = require('node:path').posix;
const { compiler, selectVersion, span, walk } = require('../73-smt-path-feasibility/ast.cjs');

function compile(version, name, content, imports, parseOnly = false) {
  const solc = compiler(version);
  const input = JSON.stringify({
    language: 'Solidity',
    sources: { [name]: { content } },
    settings: {
      ...(parseOnly && { stopAfter: 'parsing' }),
      outputSelection: { '*': { '': ['ast'] } },
    },
  });
  const raw = solc.compileStandardWrapper
    ? solc.compileStandardWrapper(input, imports)
    : solc.compile(input, { import: imports });
  const output = JSON.parse(raw);
  const errors = (output.errors || []).filter((error) => error.severity === 'error');
  return { sources: output.sources || {}, errors };
}

function sourceUnit(source) {
  const raw = Buffer.from(source.text);
  const byteToChar = raw.length === source.text.length ? null : new Uint32Array(raw.length + 1);
  if (byteToChar) {
    let byte = 0, char = 0;
    for (const point of source.text) {
      byte += Buffer.byteLength(point);
      char += point.length;
      byteToChar[byte] = char;
    }
  }
  const lines = [0];
  for (let offset = 0; offset < source.text.length; offset++)
    if (source.text.charCodeAt(offset) === 10) lines.push(offset + 1);
  function lineAt(offset) {
    let first = 0, last = lines.length;
    while (first < last) {
      const middle = (first + last) >>> 1;
      if (lines[middle] <= offset) first = middle + 1;
      else last = middle;
    }
    return first;
  }
  function location(node, base = 0) {
    const [first, last] = span(node).map((offset) => offset + base);
    const start = byteToChar ? byteToChar[first] : first;
    const end = byteToChar ? byteToChar[last] : last;
    const startLine = lineAt(start), endLine = lineAt(Math.max(start, end - 1));
    return { path: source.path, start, end, startLine, endLine, lineStart: startLine, lineEnd: endLine,
      start_line: startLine, end_line: endLine };
  }
  const sections = source.target_scope?.dependency_only_sections || source.dependency_only || [];
  const dependencyOnly = ['dependency', 'dependency_only', 'test', 'mock'].includes(source.role);
  function production(node) {
    const { startLine, endLine } = location(node);
    return !dependencyOnly && !sections.some((section) =>
      section.start_line <= startLine && endLine <= section.end_line);
  }
  const name = path.normalize(source.unit || source.path.replace(/^.*\/(?:buggy|fixed)\//, ''));
  return { name, raw, text: source.text, location, production, path: source.path };
}

function canonical(name) {
  return path.normalize(name)
    .replace(/^(?:\.\/|node_modules\/|lib\/)/, '')
    .replace(/^([^/]+)\/src\//, '$1/');
}

function registeredImports(units) {
  const files = [];
  for (const unit of units) {
    files.push({ name: unit.name, content: unit.text, unit, base: 0 });
    // Flattened sources may also be archived as explicitly named original sections.
    const markers = [...unit.text.matchAll(
      /^[ \t]*\/\/(?!\/)[ \t]*(?:File:[ \t]*)?([\w@.+~-][\w@./+~-]*\.sol)[ \t]*\r?$|^[ \t]*\/\/(?!\/)[^\n]*\(([\w@.+~-][\w@./+~-]*\.sol)\)[ \t]*\r?$/gm
    )];
    for (const [index, marker] of markers.entries()) {
      const start = marker.index + marker[0].length;
      files.push({
        name: marker[1] || marker[2],
        content: unit.text.slice(start, markers[index + 1]?.index),
        unit,
        base: Buffer.byteLength(unit.text.slice(0, start)),
      });
    }
  }
  return (name) => {
    const requested = canonical(name);
    const exact = files.filter((f) => canonical(f.name) === requested);
    const matches = exact.length ? exact : files.filter((f) =>
      canonical(f.name).endsWith('/' + requested) || requested.endsWith('/' + canonical(f.name)));
    // Distinct source identities are ambiguous even if their contents happen to agree.
    return matches.length === 1 ? matches[0] : null;
  };
}

function comparablePragmas(text) {
  // Blank comments for version selection, preserving pragma statements elsewhere.
  return text.replace(/\/\*[\s\S]*?\*\/|\/\/[^\n]*/g, (part) => part.replace(/[^\r\n]/g, ' '))
    .replace(/\bpragma\s+solidity\s+/g, '\npragma solidity ');
}

function maskPragmas(text) {
  return text.replace(/\bpragma\s+solidity\s+[^;]+;/g, (part) =>
    part.replace(/[^\r\n]/gu, (point) => ' '.repeat(Buffer.byteLength(point))));
}

function parseSources(sources) {
  const units = sources.map(sourceUnit).sort((a, b) => a.path.localeCompare(b.path));
  const provide = registeredImports(units);
  const views = [], unresolved = [];
  for (const unit of units) {
    const pragmas = comparablePragmas(unit.text);
    const version = selectVersion(pragmas) || (!/\bpragma solidity /.test(pragmas) ? '0.8.25' : null);
    const imported = new Map();
    const loadImport = (name) => {
      const file = provide(name);
      if (!file) return { error: 'Missing or ambiguous registered import' };
      imported.set(name, file);
      return { contents: file.content };
    };
    const typed = version && compile(version, unit.name, unit.text, loadImport);
    let tree = !typed?.errors.length && typed?.sources[unit.name]?.ast;
    let mode = 'typed';
    const references = new Map();
    if (tree) {
      for (const [name, source] of Object.entries(typed.sources)) {
        const original = name === unit.name ? { unit, base: 0 } : imported.get(name);
        if (!original || !source.ast) continue;
        for (const node of walk(source.ast)) {
          if (typeof node.id === 'number')
            references.set(node.id, original.unit.location(node, original.base));
        }
      }
    } else {
      mode = 'syntax';
      for (const parser of new Set([version, '0.7.6', '0.8.25'].filter(Boolean))) {
        const content = parser === version ? unit.text : maskPragmas(unit.text);
        const parsed = compile(parser, unit.name, content, () => ({ contents: '' }), true);
        if (!parsed.errors.length) tree = parsed.sources[unit.name]?.ast;
        if (tree) break;
      }
    }
    if (tree) views.push({ ...unit, tree, references, mode, version });
    else unresolved.push({ kind: 'source_frontend', path: unit.path, reason: 'syntax_tree_unavailable' });
  }
  return { views, unresolved };
}

module.exports = { parseSources };
