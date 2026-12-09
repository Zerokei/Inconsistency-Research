'use strict';
// Document slicing and field projection are frozen to the 181/182 packet layout.
const {span,walk}=require('./73-ast.cjs');
const {sourceLines}=require('./181-build.cjs');
function documents(u, host, code) {
  const defs = u.tree.nodes.filter(n => n.nodeType === 'ContractDefinition');
  const ids = new Set(host.linearizedBaseContracts);
  const selected = new Set();
  const lines = sourceLines(code);
  function include(node) {
    const [start, end] = span(node);
    const file = node.src.split(':')[2];
    const last = u.lineAt({src: (end-1) + ':1:' + file});
    for (let i = u.lineAt(node); i <= last; i++) selected.add(i);
  }
  // All bodies on this storage host, including inherited modifiers and alternate setters.
  // Direct references to declarations outside it contribute interface/library context.
  const referenced = new Set();
  for (const c of defs.filter(c => ids.has(c.id))) {
    include(c);
    for (const n of walk(c)) if (n.referencedDeclaration >= 0) referenced.add(n.referencedDeclaration);
  }
  for (const c of defs.filter(c => !ids.has(c.id))) {
    for (const n of c.nodes) if (referenced.has(n.id)) {
      selected.add(u.lineAt(c));
      include(n);
    }
  }
  for (const p of u.tree.nodes.filter(n => n.nodeType === 'PragmaDirective')) include(p);
  return [{file: u.sha.slice(0, 12), lines: [...selected].sort((a,b) => a-b)
    .filter(i => lines[i-1]?.trim()).map(i => i + ' ' + lines[i-1].trim())}];
}


module.exports = {documents};
