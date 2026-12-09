'use strict';
const {publicFunctions} = require('../runtime-scope.cjs');

const {basename} = require('node:path').posix;

function scope(units, project) {
  const views = units.map(u => {
    const identity = Object.hasOwn(u,'role_compilation') ? u.role_compilation : 'joint';
    return {...u, project, cases:identity===null ? [] : ['compiler:'+identity]};
  });
  const definitions = new Map(views.map(view => [view,new Set(view.tree.nodes
    .filter(n=>n.nodeType==='ContractDefinition').map(n=>n.name))]));
  for (const view of views.filter(u=>u.mode==='syntax')) {
    for (const dep of view.tree.nodes.filter(n=>n.nodeType==='ImportDirective')) {
      const named = (dep.symbolAliases||[]).map(s=>s.foreign?.name).filter(Boolean);
      const names = named.length ? named : [basename(dep.file||dep.absolutePath||'','.sol')];
      for (const name of names) {
        // Parse-only input lacks referencedDeclaration. Retain the frozen name
        // fallback only where an explicit import has one matching local source.
        const matches = views.filter(u=>u!==view && u.typed && u.version===view.version && definitions.get(u).has(name));
        if (matches.length!==1 || definitions.get(view).has(name)) continue;
        const marker = JSON.stringify(['import',view.path,matches[0].path,name]);
        view.cases.push(marker);
        matches[0].cases.push(marker);
      }
    }
  }
  return views;
}

// solc assigns declaration IDs within a compilation. Separate compilations can
// reuse the same IDs; the shared source-reference table identifies each build.
function effectiveHosts(contracts) {
  const builds = new Map();
  const exposed = new Map();
  for (const c of contracts.filter(c => c.u.typed)) {
    if (!builds.has(c.u.references)) builds.set(c.u.references, new Map());
    builds.get(c.u.references).set(c.n.id, c);
  }
  for (const definitions of builds.values()) {
    for (const host of definitions.values()) {
      if (!host.u.businessTargets.includes(host.n.name)) continue;
      const chain=host.n.linearizedBaseContracts.map(id=>definitions.get(id));
      if (chain.some(c=>!c)) continue;
      for (const {node} of publicFunctions(chain.map(c=>({node:c.n,view:c.u})))) {
        if (!exposed.has(node)) exposed.set(node,[]);
        exposed.get(node).push(host);
      }
    }
  }
  return exposed;
}

module.exports = {scope, effectiveHosts};
