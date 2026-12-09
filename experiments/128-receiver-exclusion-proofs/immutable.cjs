'use strict';
const path=require('node:path').posix;
const {walk}=require('../73-smt-path-feasibility/ast.cjs');
const {importIndex}=require('./context.cjs');

const named=(n,name)=>n?.nodeType==='Identifier' && n.name===name;
const atom=n=>['Identifier','Literal'].includes(n?.nodeType);
const elementary=n=>n?.typeName?.nodeType==='ElementaryTypeName' && n.typeName.name;
const pos=(v,n)=>{const {path,startLine,endLine}=v.location(n);return {path,startLine,endLine};};

// A missing transitive import need not prevent inspecting a completely local
// immutable gate. Resolve all bases to registered, compiler-typed interfaces
// or literal-only constant bases and reject shadowing before reading syntax.
function localImmutableGate(views) {
  const lookup=importIndex(views);
  function bases(v,rc) {
    const imports=v.tree.nodes.filter(n=>n.nodeType==='ImportDirective');
    if (imports.some(n=>!n.symbolAliases.length)) return;
    const symbols=new Map();
    for(const imp of imports) for(const a of imp.symbolAliases) {
      const name=a.local||a.foreign.name;
      if (symbols.has(name)) return;
      symbols.set(name,{original:a.foreign.name,file:imp.file});
    }
    const inherited=[], sites=[];
    for(const b of rc.baseContracts) {
      const name=b.baseName.name||b.baseName.namePath;
      const symbol=symbols.get(name);
      if (!symbol || !symbol.file) return;
      const requested=symbol.file.startsWith('.')?path.join(path.dirname(v.name),symbol.file):symbol.file;
      const f=lookup(requested);
      if (!f || f.view.mode!=='typed') return;
      const units=f.view.tree.nodes.filter(n=>n.nodeType==='ContractDefinition');
      const base=units.find(n=>n.name===symbol.original);
      if (!base?.linearizedBaseContracts?.length) return;
      const [start,len]=base.src.split(':').map(Number);
      if (start<f.base || start+len>f.base+Buffer.byteLength(f.text)) return;
      for(const id of base.linearizedBaseContracts||[]) {
        const c=units.find(n=>n.id===id);
        if (!c || (c.contractKind!=='interface' && !c.nodes.every(n=>
          n.nodeType==='VariableDeclaration' && n.constant && n.value?.nodeType==='Literal'))) return;
        inherited.push(...c.nodes);sites.push(pos(f.view,c));
      }
    }
    return {names:new Set([...symbols.keys(),...inherited.map(n=>n.name),...v.tree.nodes.map(n=>n.name)]),sites};
  }
  return row=>{
    const v=views.find(v=>v.path===row.entry.path && v.path===row.receiverDeclaration.path && v.mode==='syntax');
    const rc=v?.tree.nodes.find(n=>n.nodeType==='ContractDefinition' && n.name===row.receiver &&
      v.location(n).start===row.receiverDeclaration.start);
    if (!rc||rc.contractKind!=='contract'||rc.abstract||!v.production(rc)) return;
    const fn=rc.nodes.find(n=>n.nodeType==='FunctionDefinition' && n.body && v.location(n).start===row.entry.start &&
      v.location(n).end===row.entry.end && ['external','public'].includes(n.visibility));
    if (!fn||!v.production(fn)) return;
    const env=bases(v,rc);
    if (!env) return;
    function unique(name,kind) {
      if (env.names.has(name)) return;
      const matches=rc.nodes.filter(n=>n.name===name);
      if (matches.length===1 && matches[0].nodeType===kind) return matches[0];
    }
    const shadow=(m,name)=>[...walk(m)].some(n=>n.nodeType==='VariableDeclaration' && n.name===name);
    if (['msg','require','revert'].some(k=>env.names.has(k)||rc.nodes.some(n=>n.name===k))) return;
    function fieldOf(cond,pass,scope) {
      if (cond?.nodeType!=='BinaryOperation'||cond.operator!==(pass?'==':'!=')) return;
      for(const [a,b] of [[cond.leftExpression,cond.rightExpression],[cond.rightExpression,cond.leftExpression]]) {
        if (a.nodeType!=='MemberAccess'||a.memberName!=='sender'||!named(a.expression,'msg')||b.nodeType!=='Identifier') continue;
        const field=unique(b.name,'VariableDeclaration');
        if (field?.mutability==='immutable' && elementary(field)==='address' && !shadow(scope,b.name)) return field;
      }
    }
    const roleName=n=>n.modifierName?.name||n.modifierName?.namePath;
    function proof(st,scope,depth=0) {
      if (!st||depth>3||shadow(scope,'msg')||shadow(scope,'require')||shadow(scope,'revert')) return;
      let field;
      if (st.nodeType==='IfStatement' && !st.falseBody) {
        const body=st.trueBody.nodeType==='Block'?st.trueBody.statements:[st.trueBody];
        if (body.length===1 && body[0].nodeType==='RevertStatement' && !body[0].errorCall.arguments.length)
          field=fieldOf(st.condition,false,scope);
      }
      if (st.nodeType==='ExpressionStatement' && st.expression.nodeType==='FunctionCall') {
        const e=st.expression;
        if (named(e.expression,'require') && e.arguments.slice(1).every(a=>a.nodeType==='Literal')) field=fieldOf(e.arguments[0],true,scope);
        else if (e.expression.nodeType==='Identifier' && !e.arguments.length && !shadow(scope,e.expression.name)) {
          const sub=unique(e.expression.name,'FunctionDefinition');
          if (sub?.body && !sub.virtual && ['internal','private'].includes(sub.visibility) &&
              !sub.modifiers.length && !sub.parameters.parameters.length)
            return proof(sub.body.statements[0],sub,depth+1);
        }
      }
      if (field) return {kind:'local_immutable_caller',field:field.name,check:pos(v,st),
        evidence:[pos(v,field),...env.sites]};
    }
    function lock(mod) {
      const s=mod.body.statements;
      if (s.length!==4||s[2].nodeType!=='PlaceholderStatement') return false;
      const req=s[0].expression, before=s[1].expression, after=s[3].expression;
      if (!named(req?.expression,'require')||req.arguments.slice(1).some(a=>a.nodeType!=='Literal')) return false;
      const cmp=req.arguments[0], key=cmp.leftExpression?.name;
      const f=unique(key,'VariableDeclaration');
      if (cmp.operator!=='=='||!f||!/^uint\d*$/.test(elementary(f))||!named(cmp.leftExpression,key)||
          cmp.rightExpression.nodeType!=='Literal'||shadow(mod,key)) return false;
      return [before,after].every(e=>e?.nodeType==='Assignment'&&e.operator==='='&&
        named(e.leftHandSide,key)&&e.rightHandSide.nodeType==='Literal');
    }
    if (fn.modifiers.some(m=>!(m.arguments||[]).every(atom))) return;
    for (const invocation of fn.modifiers) {
      const mod=unique(roleName(invocation),'ModifierDefinition');
      if (!mod?.body||mod.virtual||mod.parameters.parameters.length||invocation.arguments?.length) return;
      const found=proof(mod.body.statements[0],mod);
      if (found) return found;
      if (!lock(mod)) return;
    }
    return proof(fn.body.statements[0],fn);
  };
}
module.exports={localImmutableGate};
