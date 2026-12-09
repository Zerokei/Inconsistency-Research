'use strict';
const fs = require('node:fs');
const crypto = require('node:crypto');
const {scope,prepare} = require('../75-authority-slot-writes/source.cjs');
const {analyzeProject} = require('../75-authority-slot-writes/detector.cjs');
const {walk,span,callable} = require('../73-smt-path-feasibility/ast.cjs');
const projects = require('./projects.json');
const frozen = require('../75-authority-slot-writes/results.json');
const catalog = {}, roles = [];
for (const project of projects) {
  const units = scope().units.filter(u=>u.project===project).map(u=>prepare(u,'/private/tmp/scalar-66-ast-v1'));
  const {hits} = analyzeProject(units);
  const check = frozen.per_project.find(p=>p.project===project);
  if(crypto.createHash('sha256').update(JSON.stringify(hits)).digest('hex')!==check.structural_sha256) throw Error(project);
  for (const h of hits.filter(h=>h.status==='review')) {
    roles.push({project,source:h.entrySource,line:h.entryLine,name:h.entryName,key:h.entryContract+'|'+h.implementationHash,
      refs:[[h.writeSource,h.writeLine],h.guardUse.condition.slice(0,2), h.guardUse.effect.slice(0,2)]});
  }
  for (const u of units) {
    const functions = [];
    for (const c of u.tree.nodes.filter(n=>n.nodeType==='ContractDefinition')) {
      for(const n of c.nodes.filter(n=>['FunctionDefinition','ModifierDefinition'].includes(n.nodeType)&&n.body)){
        const calls = new Set();
        for (const node of walk(n)){
          const e=node.nodeType==='FunctionCall'?callable(node):node.nodeType==='ModifierInvocation'?node.modifierName:null;
          if(e && e.referencedDeclaration>0) calls.add(e.referencedDeclaration);
        }
        functions.push({id:n.id,name:n.name,contract:c.name,header:u.lineAt(c),line:u.lineAt(n),end:u.lineAt({src:(span(n)[1]-1)+':0:0'}),refs:[...calls]});
      }
    }
    catalog[u.sha]={path:u.paths[0],functions};
  }
}
fs.writeFileSync(__dirname+'/static.json', JSON.stringify({catalog,roles})+'\n');
