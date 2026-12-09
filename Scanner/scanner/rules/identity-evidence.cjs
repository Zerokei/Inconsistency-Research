'use strict';
const {walk,callable}=require('./73-ast.cjs');

function context(unit) {
  const functions=[...walk(unit.tree)].filter(n=>
    n.body&&['FunctionDefinition','ModifierDefinition'].includes(n.nodeType));
  const byId=new Map(functions.map(n=>[n.id,n]));
  const start=n=>unit.lineAt(n), end=n=>unit.location(n).endLine;
  const enclosing=line=>functions.find(n=>start(n)<=line&&line<=end(n));
  function anchors(line, evidence) {
    const observations=[
      ...(evidence.local||[]).flatMap(c=>c.evidence.map(e=>[c.line,e.line])),
      ...(evidence.traces||[]).map(t=>t.map(s=>s[1])),
    ];
    return observations.flatMap(lines=>{
      const core=[...new Set([line,...lines].map(enclosing).filter(Boolean))];
      const selected=new Set(core);
      for(const n of core){
        for(const mod of n.modifiers||[]){
          const impl=byId.get(mod.modifierName.referencedDeclaration);
          if(impl) selected.add(impl);
        }
        for(const call of walk(n.body)){
          if(call.nodeType!=='FunctionCall'||!lines.includes(start(call))) continue;
          const head=callable(call), impl=byId.get(head.referencedDeclaration);
          if(impl&&head.typeDescriptions?.typeIdentifier?.startsWith('t_function_internal'))
            selected.add(impl);
        }
      }
      return [...lines,...[...selected].map(start)].map(n=>[unit.sha,n]);
    });
  }
  function modifiers(name,line,documents) {
    const fn=functions.find(n=>n.nodeType==='FunctionDefinition'&&start(n)===line&&n.name===name);
    const file=unit.sha.slice(0,10);
    const visible=new Set(documents.find(d=>d.file===file)?.lines.map(s=>Number(s.split(' ',1)[0])));
    const shown=n=>Array.from({length:end(n)-start(n)+1},(_,i)=>start(n)+i).filter(l=>visible.has(l));
    const notes=[];
    for(const mod of fn?.modifiers||[]){
      const def=byId.get(mod.modifierName.referencedDeclaration);
      if(def?.nodeType!=='ModifierDefinition'||!visible.has(start(def))) continue;
      const statements=def.body.statements;
      const stop=statements.findIndex(s=>s.nodeType==='PlaceholderStatement');
      if(stop<0||!visible.has(start(statements[stop]))) continue;
      const prefix=statements.slice(0,stop).map(s=>{
        const note={node:s.nodeType,lines:shown(s)};
        if(s.nodeType==='IfStatement'){
          note.then_lines=shown(s.trueBody);
          if(s.falseBody) note.else_lines=shown(s.falseBody);
        }
        return note;
      });
      if(!prefix.length||prefix.some(s=>!s.lines.length)) continue;
      notes.push({file,modifier:unit.text(mod.modifierName),line:start(def),
        top_level_before_placeholder:prefix,placeholder_line:start(statements[stop])});
    }
    return notes;
  }
  function reviewScope(name,line,notes,relations) {
    const fn=functions.find(n=>n.nodeType==='FunctionDefinition'&&start(n)===line&&n.name===name);
    function operand(node) {
      if(node?.nodeType==='FunctionCall'&&node.arguments.length===0){
        const target=byId.get(node.expression.referencedDeclaration);
        const statements=target?.body?.statements;
        if(node.expression.nodeType!=='Identifier'||statements?.length!==1||statements[0].nodeType!=='Return') return;
        node=statements[0].expression;
      }
      if(node?.nodeType==='Identifier'&&ids.get(node.referencedDeclaration)?.stateVariable) return 'storage';
      if(node?.nodeType==='MemberAccess'&&node.memberName==='sender'&&node.expression.name==='msg') return 'caller';
    }
    const reasons=new Set();
    for(const mod of fn?.modifiers||[]){
      const def=byId.get(mod.modifierName.referencedDeclaration);
      const visible=notes.find(n=>def&&n.line===start(def));
      if(!visible) continue;
      for(const statement of def.body.statements){
        if(statement.nodeType==='PlaceholderStatement') break;
        const call=statement.expression, cmp=call?.arguments?.[0];
        if(statement.nodeType!=='ExpressionStatement'||call?.expression?.name!=='require'||cmp?.operator!=='==') continue;
        const sides=[operand(cmp.leftExpression),operand(cmp.rightExpression)];
        if(sides.includes('storage')&&sides.includes('caller')&&
            visible.top_level_before_placeholder.some(n=>n.lines.includes(start(statement))))
          reasons.add('caller compared with stored address in modifier');
      }
    }
    const observations=Object.values(relations);
    if(observations.length&&observations.every(r=>r.evidence.length&&r.evidence.every(w=>
      w.member==='balanceOf'&&Number.isInteger(w.query_line))))
      reasons.add('all observed external queries are local balanceOf calls');
    return [...reasons];
  }
  const ids=new Map([...walk(unit.tree)].map(n=>[n.id,n]));
  return {anchors,modifiers,reviewScope};
}

module.exports={context};
