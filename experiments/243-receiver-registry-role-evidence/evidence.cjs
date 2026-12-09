'use strict';
const {walk, callable} = require('../73-smt-path-feasibility/ast.cjs');
const {receiverResolver} = require('../128-receiver-exclusion-proofs/context.cjs');

const methods = new Set(['FunctionDefinition','ModifierDefinition']);
const name = n => n?.name || n?.namePath || n?.pathNode?.name || '';
const at = span => JSON.stringify([span.path,span.start,span.end]);
const publicMethod = f => ['public','external'].includes(f.visibility);
const nodes = (root, kind) => [...walk(root)].filter(n=>n.nodeType===kind);
const rootOf = n => ['MemberAccess','IndexAccess'].includes(n?.nodeType)
  ? rootOf(n.expression || n.baseExpression) : n;
const single = items => items.length===1 ? items[0] : undefined;
const sender = n => n?.nodeType==='MemberAccess' && n.memberName==='sender' && n.expression.name==='msg';
const stateField = (f,n) => n?.nodeType==='VariableDeclaration' && f.owner.nodes.includes(n);

function indexSources(views) {
  const funcs=[], functionsAt=new Map(), siteCache=new Map();
  for (const v of views) for (const owner of v.tree.nodes) {
    if (owner.nodeType!=='ContractDefinition') continue;
    for (const fn of owner.nodes.filter(n=>methods.has(n.nodeType) && n.body && v.production(n))) {
      const f={v,owner,fn};
      funcs.push(f);
      functionsAt.set(at(v.location(fn)),f);
    }
  }
  // Typed references take precedence. A syntax-only name is usable only if the
  // declaration is unique in this lexical function and its declaring contract.
  function declaration(f,expr) {
    if (expr?.nodeType!=='Identifier') return;
    f.vars ||= [...nodes(f.fn,'VariableDeclaration'), ...f.owner.nodes.filter(n=>n.nodeType==='VariableDeclaration')];
    if (expr.referencedDeclaration!=null) return f.vars.find(n=>n.id===expr.referencedDeclaration);
    return single(f.vars.filter(n=>n.name===expr.name));
  }
  function sourceCall(edge) {
    const key=at(edge.site);
    if (!siteCache.has(key)) {
      const f=functionsAt.get(at(edge.callerEntry));
      const node=f && nodes(f.fn.body,'FunctionCall').find(n=>at(f.v.location(n))===key);
      siteCache.set(key,node ? {f,node} : null);
    }
    return siteCache.get(key);
  }
  function frame(f,site,kind,entry=f.fn) {
    return {kind,receiver:f.owner.name,signature:f.fn.name,entry:f.v.location(entry),site:f.v.location(site)};
  }
  const contractTypes=new Set(views.flatMap(v=>v.tree.nodes.filter(n=>n.nodeType==='ContractDefinition').map(n=>n.name)));
  return {funcs,sourceCall,declaration,frame,contractTypes};
}

// Establish that the receiver derives from this invocation (including a calldata
// struct member and local aliases). Ambiguous or subsequently reassigned locals
// are left unresolved, so a storage-selected receiver does not enter this lane.
function dynamicReceiver(ix,edge) {
  const call=ix.sourceCall(edge);
  if (!call) return false;
  const {f,node}=call;
  const visiting=new Set();
  function follows(expr) {
    if (expr?.nodeType==='FunctionCall' && expr.arguments.length===1 &&
        (expr.kind==='typeConversion' || (!expr.kind && ix.contractTypes.has(name(expr.expression)))))
      return follows(expr.arguments[0]);
    const base=rootOf(expr), decl=ix.declaration(f,base);
    if (!decl || stateField(f,decl) || visiting.has(decl)) return false;
    if (nodes(f.fn.body,'Assignment').some(a=>ix.declaration(f,a.leftHandSide)===decl)) return false;
    if (f.fn.parameters.parameters.includes(decl)) return true;
    visiting.add(decl);
    const init=nodes(f.fn.body,'VariableDeclarationStatement').find(s=>
      s.declarations.length===1 && s.declarations[0]===decl && f.v.location(s).end<=edge.site.start);
    return !!init && follows(init.initialValue);
  }
  return follows(callable(node).expression);
}

function rejected(stmt) {
  const body=stmt?.nodeType==='Block' ? single(stmt.statements) : stmt;
  return body?.nodeType==='RevertStatement' || body?.expression?.expression?.name==='revert';
}
function checkedPredicates(fn) {
  const checks=[];
  // Keep only top-level blocking tests before modifier handoff.
  for (const s of fn.body.statements) {
    if (s.nodeType==='PlaceholderStatement') break;
    const e=s.expression;
    if (s.nodeType==='IfStatement' && !s.falseBody && rejected(s.trueBody) && s.condition.operator==='!')
      checks.push(s.condition.subExpression);
    if (s.nodeType==='ExpressionStatement' && ['require','assert'].includes(e?.expression?.name))
      checks.push(e.arguments[0]);
  }
  return checks;
}
function memberCheck(ctx,expr) {
  if (expr?.nodeType==='BinaryOperation' && expr.operator==='&&')
    return [...memberCheck(ctx,expr.leftExpression),...memberCheck(ctx,expr.rightExpression)];
  let base;
  if (expr?.nodeType==='IndexAccess' && sender(expr.indexExpression)) base=expr.baseExpression;
  if (expr?.nodeType==='FunctionCall' && expr.arguments.length===1 && sender(expr.arguments[0]) &&
      callable(expr).memberName==='contains') {
    const fn=ctx.byId.get(callable(expr).referencedDeclaration);
    if (ctx.owner.get(fn)?.contractKind==='library' && fn.stateMutability==='view' &&
        fn.returnParameters.parameters[0]?.typeDescriptions?.typeString==='bool') base=callable(expr).expression;
  }
  const field=ctx.byId.get(base?.referencedDeclaration);
  return field?.stateVariable && ctx.members.includes(field) ? [field] : [];
}
function roleEvidence(resolve,candidate) {
  const ctx=resolve(candidate);
  if (!ctx) return [];
  const evidence=[];
  const frame=(fn,n,kind,entry=fn)=>({kind,receiver:ctx.owner.get(fn)?.name || ctx.rc.name,
    signature:fn.name,entry:ctx.loc(entry),site:ctx.loc(n)});
  const methodsWithBody=ctx.members.filter(n=>methods.has(n.nodeType) && n.body);
  const checked=[ctx.fn,...ctx.fn.modifiers.map(m=>ctx.dispatch(m.modifierName)).filter(Boolean)];
  for (const guard of checked) for (const predicate of checkedPredicates(guard)) {
    for (const field of memberCheck(ctx,predicate)) {
      const context=[];
      for (const writer of methodsWithBody) {
        const assignments=nodes(writer.body,'Assignment');
        const keys=[];
        for (const a of assignments) {
          const lhs=a.leftHandSide;
          if (lhs.nodeType==='IndexAccess' && lhs.baseExpression.referencedDeclaration===field.id)
            keys.push(lhs.indexExpression);
        }
        for (const call of nodes(writer.body,'FunctionCall')) {
          const h=callable(call);
          if (['add','remove'].includes(h.memberName) && h.expression?.referencedDeclaration===field.id &&
              call.arguments.length===1) keys.push(call.arguments[0]);
        }
        if (!keys.length) continue;
        context.push(frame(writer,keys[0],'state_membership_writer'));
        if (writer.documentation?.src) context.push(frame(writer,writer.documentation,'state_membership_documentation',writer.documentation));
        for (const a of assignments) {
          const lhs=a.leftHandSide;
          const role=ctx.byId.get(lhs.baseExpression?.referencedDeclaration);
          if (lhs.nodeType!=='IndexAccess' || !role?.stateVariable || role===field ||
              !ctx.members.includes(role) || !/^(bool|enum \S+)$/.test(lhs.typeDescriptions?.typeString || '') ||
              !keys.some(k=>keyForm(k) && keyForm(k)===keyForm(lhs.indexExpression))) continue;
          context.push(frame(writer,role,'state_coindexed_declaration',role));
          // Show how consumers distinguish the class registered for this same key.
          for (const consumer of methodsWithBody) for (const branch of nodes(consumer.body,'IfStatement')) {
            if (nodes(branch.condition,'Identifier').some(n=>n.referencedDeclaration===role.id))
              context.push(frame(consumer,branch.condition,'state_class_consumer'));
          }
        }
      }
      if (context.length) evidence.push(frame(guard,predicate,'state_membership_guard'),
        frame(guard,field,'state_membership_declaration',field),...context);
    }
  }
  return evidence;
}
function keyForm(n) {
  if (n?.nodeType==='Identifier' && Number.isInteger(n.referencedDeclaration)) return String(n.referencedDeclaration);
  if (n?.nodeType==='MemberAccess' && keyForm(n.expression))
    return keyForm(n.expression)+'.'+n.memberName;
}

function registryEvidence(ix,edge) {
  const call=ix.sourceCall(edge);
  if (!call) return [];
  const {f,node}=call;
  const blocks=nodes(f.fn.body,'Block');
  for (const block of blocks) {
    const pos=block.statements.findIndex(s=>s.nodeType==='VariableDeclarationStatement' && s.initialValue===node ||
      s.expression?.nodeType==='Assignment' && s.expression.rightHandSide===node);
    if (pos<0) continue;
    const s=block.statements[pos], result=s.declarations ? single(s.declarations) : ix.declaration(f,s.expression.leftHandSide);
    if (!result) continue;
    const evidence=[];
    for (const later of block.statements.slice(pos+1)) {
      const a=later.expression;
      if (a?.nodeType!=='Assignment' || a.operator!=='=') continue;
      if (ix.declaration(f,a.leftHandSide)===result) break;
      const lhs=a.leftHandSide, field=ix.declaration(f,lhs.baseExpression);
      const rhs=a.rightHandSide;
      const cast=rhs.nodeType==='FunctionCall' && rhs.arguments.length===1 &&
        (rhs.kind==='typeConversion' || (rhs.expression.name===result.typeName?.pathNode?.name));
      if (lhs.nodeType!=='IndexAccess' || !stateField(f,field) || field.typeName?.nodeType!=='Mapping' ||
          ix.declaration(f,cast ? rhs.arguments[0] : rhs)!==result) continue;
      const getters=ix.funcs.filter(g=>g.owner===f.owner && publicMethod(g.fn) &&
        ['view','pure'].includes(g.fn.stateMutability) && g.fn.parameters.parameters.length===1);
      for (const getter of getters) {
        const read=single(getter.fn.body.statements);
        const output=read?.expression;
        const value=read?.nodeType==='Return' ? output : output?.nodeType==='Assignment' &&
          getter.fn.returnParameters.parameters.includes(ix.declaration(getter,output.leftHandSide)) ? output.rightHandSide : null;
        if (value?.nodeType!=='IndexAccess' || ix.declaration(getter,value.baseExpression)!==field ||
            ix.declaration(getter,value.indexExpression)!==getter.fn.parameters.parameters[0]) continue;
        const consumers=lookupConsumers(ix,getter);
        if (consumers.length) evidence.push(ix.frame(f,a,'state_registration_write'),
          ix.frame(getter,value,'state_registration_lookup'),...consumers);
      }
    }
    return evidence;
  }
  return [];
}
function lookupConsumers(ix,getter) {
  const interfaces=new Set([getter.owner.name,...getter.owner.baseContracts.map(b=>name(b.baseName))]);
  const consumers=[];
  for (const f of ix.funcs) {
    if (f.owner===getter.owner) continue;
    const guards=nodes(f.fn.body,'IfStatement').filter(b=>rejected(b.trueBody)).map(b=>b.condition);
    guards.push(...nodes(f.fn.body,'FunctionCall').filter(n=>['require','assert'].includes(callable(n).name)).map(n=>n.arguments[0]));
    const uses=guards.filter(Boolean).map(condition=>({expression:condition}));
    for (const s of nodes(f.fn.body,'VariableDeclarationStatement')) {
      const decl=single(s.declarations);
      if (decl && s.initialValue && !nodes(f.fn.body,'Assignment').some(a=>ix.declaration(f,a.leftHandSide)===decl) &&
          guards.some(g=>g && f.v.location(g).start>f.v.location(s).end && nodes(g,'Identifier').some(n=>ix.declaration(f,n)===decl)))
        uses.push({expression:s.initialValue});
    }
    for (const use of uses) {
      for (const call of nodes(use.expression,'FunctionCall')) {
        const h=callable(call);
        if (h.memberName!==getter.fn.name || call.arguments.length!==1) continue;
        const field=ix.declaration(f,h.expression);
        if (!stateField(f,field) || !interfaces.has(name(field.typeName))) continue;
        if (h.referencedDeclaration!=null && getter.fn.functionSelector) {
          const ref=f.v.tree.nodes.flatMap(c=>c.nodes||[]).find(n=>n.id===h.referencedDeclaration);
          if (ref?.functionSelector !== getter.fn.functionSelector) continue;
        }
        // With incomplete type information, refuse nominally overloaded readers.
        if (!getter.fn.functionSelector && ix.funcs.some(o=>o.owner===getter.owner && o!==getter &&
            o.fn.name===getter.fn.name && o.fn.parameters.parameters.length===call.arguments.length)) continue;
        consumers.push(ix.frame(f,call,'state_registration_consumer'));
      }
    }
  }
  return consumers;
}
module.exports={indexSources,dynamicReceiver,roleEvidence,registryEvidence,receiverResolver};
