// Rebuild numbered source documents for new Taint entries from the registered source scope.
'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {sha} = require('../73-smt-path-feasibility/ast.cjs');

const {spec, selections} = JSON.parse(fs.readFileSync(0, 'utf8'));
const {views} = parseSources(loadSources(spec));
const result = {};
for (const s of selections) {
  const v = views.find(v => v.path === s.path && v.mode === 'typed');
  assert(v && sha(v.raw) === s.unit);
  const owners = v.tree.nodes.filter(n => n.nodeType === 'ContractDefinition');
  const host = owners.find(n => n.name === s.contract && v.production(n) &&
    n.nodes.some(f => f.name === s.name && v.location(f).startLine === s.line));
  assert(host);
  const keep = new Set();
  function add(node) {
    const {startLine, endLine} = v.location(node);
    for (let i = startLine; i <= endLine; i++) keep.add(i);
  }
  add(host);
  for (const f of s.fragments) {
    const nodes = owners.filter(n => n.name === f.owner).flatMap(n => n.nodes)
      .filter(n => n.name === f.name && v.location(n).startLine === f.line);
    assert.equal(nodes.length, 1);
    add(nodes[0]);
  }
  const lines = v.text.replace(/\/\/[^\n]*|\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'/g,
    token => token.startsWith('/') ? token.replace(/[^\n]/g, ' ') : token).split('\n');
  result[s.key] ??= {};
  result[s.key][s.unit] = [...keep].sort((a,b) => a-b).filter(i => lines[i-1].trim())
    .map(i => [i,lines[i-1].trim()]);
}
process.stdout.write(JSON.stringify(result));
