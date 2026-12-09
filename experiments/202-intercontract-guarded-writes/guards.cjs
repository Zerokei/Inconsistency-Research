// A sufficient syntactic implication check: assume the mapped predicate is false.
// Only discard a candidate when recognized tests necessarily reject before its effect.
'use strict';
const {params,norm,summarize} = require('../146-chiral-path-retrieval/graph.cjs');
const {walk} = require('../73-smt-path-feasibility/ast.cjs');
const offset = n => Number(n.src.split(':')[0]);

function term(node, env) {
  if (!node) return undefined;
  if (node.nodeType === 'Identifier') return env.get(node.name);
  if (node.nodeType === 'MemberAccess') {
    const base = term(node.expression,env);
    if (base) return base+'.'+norm(node.memberName);
  }
  if (node.nodeType === 'IndexAccess') {
    const base = term(node.baseExpression,env), key = term(node.indexExpression,env);
    if (base && key) return base+'['+key+']';
  }
  if (node.nodeType === 'FunctionCall' && node.arguments.length===1) {
    const head = term(node.expression,env), arg = term(node.arguments[0],env);
    if (head && arg) return head+'('+arg+')';
  }
}

function truth(node, env, expected) {
  if (!node) return undefined;
  const left = node.leftExpression, right = node.rightExpression;
  if (node.nodeType==='Literal' && node.kind==='bool') return node.value==='true';
  if (node.operator==='!') {
    const sub = truth(node.subExpression,env,expected);
    return sub===undefined ? sub : !sub;
  }
  if (['==','!='].includes(node.operator)) {
    const a = term(left,env), b = term(right,env);
    if (a && b && [a+'=='+b,b+'=='+a].includes(expected)) return node.operator==='!=';
  }
  if (['&&','||'].includes(node.operator)) {
    const a=truth(left,env,expected), b=truth(right,env,expected);
    if (node.operator==='&&') {
      if (a===false || b===false) return false;
      if (a===true && b===true) return true;
    } else {
      if (a===true || b===true) return true;
      if (a===false && b===false) return false;
    }
  }
  if (term(node,env)===expected) return false;
  if (node.nodeType==='IndexAccess' &&
      term(node.baseExpression,env)+'('+term(node.indexExpression,env)+')'===expected) return false;
}

function rejects(ctx, method, expected, limit, incoming, parents=new Set()) {
  if (!method.node.body || parents.has(method)) return false;
  const env = new Map([['msg','msg']]);
  for (const c of ctx.chain) for (const [name,f] of c.fields) env.set(name,ctx.storageId+'/'+f.key);
  params(method.node).forEach((p,i)=>env.set(p.name,incoming ? incoming[i] : norm(p.name)));
  const next = new Set(parents).add(method);
  for (const mod of method.node.modifiers || []) {
    const args=mod.arguments || [], target=ctx.target(method,mod.modifierName,args.length,true);
    if (target && rejects(ctx,target,expected,Infinity,args.map(a=>term(a,env)),next)) return true;
  }
  function outcome(stmt, locals) {
    if (!stmt) return 'continue';
    if (offset(stmt)>=limit || ['PlaceholderStatement','Return','InlineAssembly','ForStatement',
      'WhileStatement','DoWhileStatement','TryStatement'].includes(stmt.nodeType)) return 'unknown';
    if (stmt.nodeType==='Block' || stmt.nodeType==='UncheckedBlock') {
      for (const part of stmt.statements) {
        const result = outcome(part,locals);
        if (result!=='continue') return result;
      }
      return 'continue';
    }
    if (stmt.nodeType==='IfStatement') {
      const cond=truth(stmt.condition,locals,expected);
      if (cond!==undefined) return outcome(cond ? stmt.trueBody : stmt.falseBody,locals);
      const a=outcome(stmt.trueBody,new Map(locals)), b=outcome(stmt.falseBody,new Map(locals));
      if (a===b && a!=='continue') return a;
      if ([a,b].includes('unknown')) return 'unknown';
    }
    const call=stmt.expression;
    if (stmt.nodeType==='RevertStatement' || call?.expression?.name==='revert') return 'reject';
    if (call?.nodeType==='FunctionCall') {
      if (['require','assert'].includes(call.expression.name) && truth(call.arguments[0],locals,expected)===false)
        return 'reject';
      const target=ctx.target(method,call.expression,call.arguments.length);
      if (target && ['pure','view'].includes(target.node.stateMutability) &&
          rejects(ctx,target,expected,Infinity,call.arguments.map(a=>term(a,locals)),next)) return 'reject';
    }
    for (const n of walk(stmt))
      if (n.nodeType==='Assignment' && n.leftHandSide.nodeType==='Identifier') locals.delete(n.leftHandSide.name);
    for (const d of stmt.declarations || [])
      if (d) locals.set(d.name,stmt.declarations.length===1 ? term(stmt.initialValue,locals) : undefined);
    return 'continue';
  }
  return outcome(method.node.body,env)==='reject';
}

function filtered(ctx, method, evidence) {
  const firstWrite=Math.min(...summarize(ctx,method,new Map()).buckets.filter(b=>b.f.write.size).map(b=>b.at));
  return evidence.filter(e=>{
    const expected=e.obligation ? 'msg.sender=='+norm(e.a.subject) : e.predicate;
    let limit=firstWrite;
    if (e.obligation) {
      // Caller and a non-reassigned address parameter remain stable past the call.
      // A later unconditional revert rolls back the nested write as well.
      const param=params(method.node).find(p=>p.name===e.a.subject);
      const reassigned=[...walk(method.node.body)].some(n=>n.nodeType==='InlineAssembly' ||
        (n.nodeType==='Assignment' && [...walk(n.leftHandSide)].some(x=>x.name===param?.name)) ||
        (n.nodeType==='UnaryOperation' && n.operator==='delete' && n.subExpression.name===param?.name));
      limit=reassigned ? e.a.call.offset : Infinity;
    }
    return !rejects(ctx,method,expected,limit);
  });
}
module.exports={filtered};
