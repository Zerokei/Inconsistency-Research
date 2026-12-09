'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {compile, sourceUnit, root} = require('../75-authority-slot-writes/source.cjs');
const {sha, compiler, walk, callable, span} = require('../73-smt-path-feasibility/ast.cjs');
const {sourceView, declarationIndex, withFunctionDeclarations} = require('../_shared/src/detection/function_declarations.cjs');
const plan = require('./manifest.json');
const src = Object.values(plan.sources)[0];
const raw = fs.readFileSync(path.join(root,src.path));
if(sha(raw)!==src.sha256) throw Error('source hash mismatch');
const tree=compile('0.8.6',raw.toString()), u=sourceUnit({sha:src.sha256},raw,tree,'typed');
if(process.argv[2]==='declarations') {
  const packet=JSON.parse(fs.readFileSync(0,'utf8'));
  const index=declarationIndex(tree,raw,compiler('0.8.6').version());
  const source = new Map([[src.sha256.slice(0,10),{index,view:sourceView(raw)}]]);
  process.stdout.write(JSON.stringify(withFunctionDeclarations(packet,source)));
} else {
  // Same function-catalog construction as frozen experiment 86's static.cjs.
  const functions=[];
  for(const c of tree.nodes.filter(n=>n.nodeType==='ContractDefinition')) {
    for(const n of c.nodes.filter(n=>['FunctionDefinition','ModifierDefinition'].includes(n.nodeType)&&n.body)) {
      const refs=new Set();
      for(const node of walk(n)) {
        const e=node.nodeType==='FunctionCall'?callable(node):node.nodeType==='ModifierInvocation'?node.modifierName:null;
        if(e && e.referencedDeclaration>0) refs.add(e.referencedDeclaration);
      }
      functions.push({id:n.id,name:n.name,contract:c.name,header:u.lineAt(c),line:u.lineAt(n),end:u.lineAt({src:(span(n)[1]-1)+':0:0'}),refs:[...refs]});
    }
  }
  process.stdout.write(JSON.stringify(functions));
}
