'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {walk, span, sha} = require('../73-smt-path-feasibility/ast.cjs');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');

function fragment(view, owner, node) {
  const [start, end] = span(node);
  const source = view.raw.subarray(start, end).toString().replace(
    /\/\/[^\n]*|\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'/g,
    part => part.startsWith('/') ? part.replace(/[^\n]/g, ' ') : part
  ).split('\n').map(line => line.trim()).filter(Boolean).join('\n');
  return {owner, name:node.name, line:view.location(node).startLine, source};
}

function project(spec, selections) {
  const {views} = parseSources(loadSources(spec));
  const out = [];
  for (const view of views.filter(v => v.mode === 'typed')) {
    const functions = new Map();
    for (const owner of view.tree.nodes.filter(n => n.nodeType === 'ContractDefinition')) {
      for (const node of owner.nodes.filter(n => ['FunctionDefinition','ModifierDefinition'].includes(n.nodeType)))
        functions.set(node.id,{owner:owner.name, node});
    }
    for (const {key, contract, name, path, line, parents} of selections.filter(s => s.path === view.path)) {
      const find = (n, l) => {
        const options = [...functions.values()].filter(f => f.owner===contract && f.node.name===n && view.location(f.node).startLine===l);
        assert.equal(options.length,1); return options[0].node;
      };
      const child = find(name, line);
      const starts = [child, ...parents.map(p => find(p.name,p.line))];
      const selected = new Set(starts.map(n => n.id));
      const omitted = new Set();
      let frontier = [...selected];
      for (let depth=0; frontier.length; depth++) {
        const next = [];
        for (const id of frontier) {
          for (const ref of walk(functions.get(id).node)) {
            const target = ref.referencedDeclaration;
            if (!functions.has(target) || selected.has(target)) continue;
            if (depth>=2) { omitted.add(functions.get(target).node.name); continue; }
            selected.add(target); next.push(target);
          }
        }
        frontier = next;
      }
      const definitions = [...selected].map(id => {
        const {owner,node} = functions.get(id);
        return fragment(view, owner, node);
      });
      out.push({key,path,line,unit:sha(view.raw),parents:parents.map(p=>[p.name,p.line]),definitions,
                depth_boundary:[...omitted].sort()});
    }
  }
  assert.equal(out.length,selections.length);
  return out;
}
const {spec,selections}=JSON.parse(fs.readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify(project(spec,selections)));
