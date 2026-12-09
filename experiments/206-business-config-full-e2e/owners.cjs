const fs=require('fs'),path=require('path'),base=process.cwd()+'/experiments/',{compile}=require(base+'75-authority-slot-writes/source.cjs'),{walk}=require(base+'73-smt-path-feasibility/ast.cjs');
const repaired=new Set(require('../192-business-config-project-ast/manifest.json').targets.map(t=>t.source_sha256));
const queue=require('./inventory.json').filter(r=>!repaired.has(r.source)),units=require(base+'183-business-config-corpus/units.json'),rows=[];
for(const sha of new Set(queue.filter(e=>e.evidence.every(v=>v.status==='caller_gate_review')).map(e=>e.source))){
 const u=units.find(u=>u.sha===sha),bytes=fs.readFileSync(u.path),tree=compile(u.version,bytes.toString()),all=new Map([...walk(tree)].map(n=>[n.id,n]));
 const line=n=>bytes.subarray(0,Number(n.src.split(':')[0])).toString().split('\n').length;
 for(const e of queue.filter(e=>e.source===sha&&e.evidence.every(v=>v.status==='caller_gate_review'))){
  const host=tree.nodes.find(n=>n.name===e.instance&&n.nodeType==='ContractDefinition'),chain=host.linearizedBaseContracts.map(k=>all.get(k)),fn=chain.flatMap(c=>c.nodes).find(n=>n.nodeType==='FunctionDefinition'&&n.name===e.entry&&line(n)===e.entryLine);
  function resolve(expr,kind){
   const def=all.get(expr?.referencedDeclaration);if(!def||def.nodeType!==kind||def.parameters?.parameters?.length!==0)return null;
   if(def.visibility==='private')return def;
   return chain.flatMap(c=>c.nodes).find(n=>n.nodeType===kind&&n.name===def.name&&n.parameters?.parameters?.length===0);
  }
  function getter(n,depth=0){
   if(!n||depth>4)return;
   if(n.nodeType==='MemberAccess'&&n.expression?.name==='msg'&&n.memberName==='sender')return 'caller';
   const v=all.get(n.referencedDeclaration);
   if(v?.stateVariable&&['owner','_owner','_OWNER_'].includes(v.name)&&/^address/.test(v.typeDescriptions.typeString))return 'owner';
   if(n.nodeType!=='FunctionCall'||n.arguments.length)return;
   const f=resolve(n.expression,'FunctionDefinition');if(f?.modifiers?.length||f?.body?.statements?.length!==1)return;
   const s=f.body.statements[0];if(s.nodeType==='Return')return getter(s.expression,depth+1);
  }
  function check(s,depth=0){
   if(!s||depth>3)return false;
   if(s.nodeType==='IfStatement'&&!s.falseBody){
    const act=s.trueBody.nodeType==='Block'&&s.trueBody.statements.length===1?s.trueBody.statements[0]:s.trueBody;
    return act.nodeType==='RevertStatement'&&compare(s.condition,'!=');
   }
   const x=s.expression;if(x?.nodeType!=='FunctionCall')return false;
   if(x.expression.name==='require'&&x.expression.typeDescriptions?.typeIdentifier?.startsWith('t_function_require'))return compare(x.arguments[0],'==');
   const f=resolve(x.expression,'FunctionDefinition');return !x.arguments.length&&!f?.modifiers?.length&&f?.body?.statements?.length===1&&check(f.body.statements[0],depth+1);
  }
  function compare(n,op){return n?.operator===op&&[getter(n.leftExpression),getter(n.rightExpression)].sort().join(',')==='caller,owner';}
  const mod=resolve(fn?.modifiers?.[0]?.modifierName,'ModifierDefinition'),ss=mod?.body?.statements;
  if(ss?.length===2&&ss[1].nodeType==='PlaceholderStatement'&&check(ss[0]))rows.push([e.key,e.instance+'.'+e.entry,u.path,line(mod)]);
 }
}
process.stdout.write(JSON.stringify(rows));
