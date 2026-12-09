'use strict';
// Decide which question to ask. Neither trigger is a safe verdict.
const fs = require('node:fs'), path = require('node:path'), assert = require('node:assert/strict');
const exp = path.resolve(__dirname,'../..');
const read = file => JSON.parse(fs.readFileSync(path.join(exp,file)));
const {scope,prepare} = require(path.join(exp,'75-authority-slot-writes/source.cjs'));
const {walk,sha} = require(path.join(exp,'73-smt-path-feasibility/ast.cjs'));
const original = '88-relation-taint/relations.json';
const raw=fs.readFileSync(path.join(exp,original));
assert.equal(sha(raw),read('88-relation-taint/manifest.json').relations_sha256);
const rows=JSON.parse(raw), inv=read('86-full-detector-e2e/inventory.json');
const notes=read('92-authorization-effect-review/v2/modifiers.json'), units=scope().units, out={};
for (const hash of new Set(Object.keys(rows).map(k=>inv[k].source))) {
  const s=prepare(units.find(u=>u.sha===hash),process.env.AUTHORITY_AST_CACHE);
  const nodes=[...walk(s.tree)], ids=new Map(nodes.map(n=>[n.id,n]));
  function operand(node) {
    if (node?.nodeType==='FunctionCall' && node.arguments.length===0) {
      const target=ids.get(node.expression.referencedDeclaration);
      const body=target?.body?.statements;
      if (node.expression.nodeType!=='Identifier' || body?.length!==1 || body[0].nodeType!=='Return') return;
      node=body[0].expression;
    }
    if (node?.nodeType==='Identifier' && ids.get(node.referencedDeclaration)?.stateVariable) return 'storage';
    if (node?.nodeType==='MemberAccess' && node.memberName==='sender' && node.expression.name==='msg') return 'caller';
  }
  for (const key of Object.keys(rows).filter(k=>inv[k].source===hash)) {
    const reasons=[];
    const fn=nodes.find(n=>n.nodeType==='FunctionDefinition' && n.name===inv[key].name && s.lineAt(n)===inv[key].line);
    for (const mod of fn.modifiers) {
      const def=ids.get(mod.modifierName.referencedDeclaration);
      const visible=notes[key].find(n=>def && n.line===s.lineAt(def));
      if (!visible) continue;
      for (const stmt of def.body.statements) {
        if (stmt.nodeType==='PlaceholderStatement') break;
        const call=stmt.expression, cmp=call?.arguments?.[0];
        if (stmt.nodeType!=='ExpressionStatement' || call?.expression?.name!=='require' || cmp?.operator!=='==') continue;
        const sides=[operand(cmp.leftExpression),operand(cmp.rightExpression)];
        if (sides.includes('storage') && sides.includes('caller') &&
            visible.top_level_before_placeholder.some(n=>n.lines.includes(s.lineAt(stmt)))) {
          reasons.push('caller compared with stored address in modifier');
        }
      }
    }
    const observations=Object.values(rows[key]);
    if (observations.length && observations.every(r=>r.evidence.length && r.evidence.every(
      w=>w.member==='balanceOf' && Number.isInteger(w.query_line)))) {
      reasons.push('all observed external queries are local balanceOf calls');
    }
    out[key]=[...new Set(reasons)];
  }
}
const dst=path.join(__dirname,'scope.json'), bytes=JSON.stringify(out,null,2)+'\n';
if (fs.existsSync(dst)) assert.equal(fs.readFileSync(dst,'utf8'),bytes);
else fs.writeFileSync(dst,bytes,{flag:'wx'});
console.log(Object.values(out).filter(x=>x.length).length,'entries using calibrated prompt');
