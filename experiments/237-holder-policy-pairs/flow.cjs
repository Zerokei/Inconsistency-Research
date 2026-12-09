'use strict';

// Versioned path interpreter derived from 236. Capture each supported write and its path conditions.

const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {indexSources, callerContext, params} = require('../146-chiral-path-retrieval/graph.cjs');
const {walk} = require('../73-smt-path-feasibility/ast.cjs');

const CALLER = 'msg.sender', ZERO = '0';
const type = n => n?.typeDescriptions?.typeString;
const ref = (m,n) => ({contract:m.owner.node.name, method:m.sig, unit:m.loc.path, line:m.view.location(n).startLine});
const term = (kind, value, children = [], details = {}) => ({kind, value, children, ...details});
const symbol = value => term('symbol', value);
const display = t => t.children.length ? t.value+'('+t.children.map(display).join(',')+')' : t.value;
const same = (a,b) => a && b && display(a) === display(b);
const truth = (x, state, reason, where) => ({...state, tests:[...state.tests,{x,reason,where}]});
const not = x => term('op','!',[x]);
const isRevert = n => n && (n.nodeType === 'RevertStatement' ||
  n.nodeType === 'ExpressionStatement' && n.expression?.expression?.name === 'revert' ||
  n.nodeType === 'Block' && n.statements.length === 1 && isRevert(n.statements[0]));

// Only map an effect to a balance or an approval when the public getter exposes that exact slot.
function ledger(ctx, sig) {
  const getter = ctx.entries.get(sig);
  if (!getter) return;
  const returns = [...walk(getter.node.body)].filter(n => n.nodeType === 'Return');
  if (returns.length !== 1) return;
  const e = returns[0].expression;
  if (e?.nodeType !== 'IndexAccess' || e.indexExpression?.referencedDeclaration !== params(getter.node)[0].id) return;
  return ctx.index.ref(getter.view,e.baseExpression.referencedDeclaration)?.key;
}

// Only treat a Boolean query as a subject policy if it looks up persistent state using that address.
function subjectQuery(ctx, fn, formal) {
  for (const n of walk(fn.node.body)) {
    if (n.nodeType!=='IndexAccess' || n.indexExpression?.referencedDeclaration!==formal.id) continue;
    let base=n.baseExpression;
    while (base?.nodeType==='IndexAccess' || base?.nodeType==='MemberAccess')
      base=base.baseExpression || base.expression;
    if (ctx.index.ref(fn.view,base?.referencedDeclaration)?.node.stateVariable) return ref(fn,n);
  }
}

function analyzeEntry(ctx, entry, books) {
  const uncertain = new Set(), calls = new Set();
  let steps = 0;
  function expr(m,n,env) {
    if (!n) return symbol('?');
    const part = e => expr(m,e,env);
    if (n.nodeType === 'Identifier') {
      if (env.has(n.referencedDeclaration)) return env.get(n.referencedDeclaration);
      const d = ctx.index.ref(m.view,n.referencedDeclaration);
      return d?.node.stateVariable ? term('storage',d.key,[],{name:d.node.name}) : symbol(m.key+'@'+n.src);
    }
    if (n.nodeType === 'Literal') return symbol(n.value ?? '?');
    if (n.nodeType === 'MemberAccess' && n.expression.name === 'msg' && n.memberName === 'sender') return symbol(CALLER);
    if (n.nodeType === 'IndexAccess') return term('index','[]',[part(n.baseExpression),part(n.indexExpression)]);
    if (n.nodeType === 'UnaryOperation') return term('op',n.operator,[part(n.subExpression)]);
    if (n.nodeType === 'BinaryOperation') return term('op',n.operator,[part(n.leftExpression),part(n.rightExpression)]);
    if (n.nodeType !== 'FunctionCall') return symbol(m.key+'@'+n.src);
    const args=n.arguments.map(part), head=n.expression;
    if (n.kind==='typeConversion' && args.length===1 && /^address/.test(type(n))) return args[0];
    const fn=ctx.target(m,head,args.length);
    if (!fn) return symbol(m.key+'@'+n.src);
    if (fn.sig==='_msgSender()') {
      const ret=fn.node.body?.statements;
      if (ret?.length===1 && ret[0].expression?.expression?.name==='msg' && ret[0].expression.memberName==='sender')
        return symbol(CALLER);
    }
    const at=ref(m,n);
    if (['ownerOf(uint256)','isApprovedForAll(address,address)','allowance(address,address)'].includes(fn.sig))
      return term('standard',fn.sig,args,{at, declaration:fn.key});
    const formals=params(fn.node), addr=formals.flatMap((p,i)=>type(p)==='address'?[i]:[]);
    if (addr.length===1 && type(n)==='bool' && fn.node.stateMutability==='view' && fn.node.body) {
      const i=addr[0], policy=[fn.key,...args.filter((_,j)=>j!==i).map(display)].join('|');
      const lookup=subjectQuery(ctx,fn,formals[i]);
      if (lookup) return term('policy',fn.key,args,{policy,subject:args[i],predicate:fn.node.name,lookup,at});
    }
    return term('call',fn.key,args);
  }

  function enter(m,args,state,path) {
    if (path.includes(m) || path.length>=14) { uncertain.add('call depth or recursion'); return []; }
    calls.add(m.key);
    const active=[...path,m], env=new Map(params(m.node).map((p,i)=>[p.id,args[i]]));
    const scopes=m.node.modifiers || [];
    function layer(i, s) {
      if (i===scopes.length) return block(m,m.node.body?.statements||[],s,active);
      const inv=scopes[i], mod=ctx.target(m,inv.modifierName,inv.arguments?.length||0,true);
      if (!mod?.node.body) {uncertain.add('unresolved modifier');return [];}
      const actual=(inv.arguments||[]).map(a=>expr(m,a,s.env));
      const modEnv=new Map(params(mod.node).map((p,j)=>[p.id,actual[j]]));
      const continuation=t=>layer(i+1,{...t,env:s.env}).map(v=>({...v,env:t.env}));
      return block(mod,mod.node.body.statements,{...s,env:modEnv},[...active,mod],continuation)
        .map(v=>({...v,env:s.env}));
    }
    return layer(0,{...state,env,exited:false}).map(s=>({...s,env:state.env,exited:false}));
  }

  function block(m, statements, state, path, next) {
    let states=[state];
    for (const n of statements) {
      states=states.flatMap(s=>s.exited?[s]:statement(m,n,s,path,next));
      if (states.length>160) { uncertain.add('path bound'); return []; }
      if (!states.length) break;
    }
    return states;
  }
  function statement(m,n,s,path,next) {
    if (++steps>30000) {uncertain.add('step bound');return [];}
    if (!n) return [s];
    const e=n.expression, value=x=>expr(m,x,s.env);
    if (isRevert(n)) return [];
    if (['Block','UncheckedBlock'].includes(n.nodeType)) return block(m,n.statements,s,path,next);
    if (n.nodeType==='PlaceholderStatement') return next?next(s):[s];
    if (n.nodeType==='IfStatement') {
      const x=value(n.condition),at=ref(m,n.condition);
      const yes=truth(x,s,isRevert(n.falseBody)?'guard':'branch',at);
      const no=truth(not(x),s,isRevert(n.trueBody)?'guard':'branch',at);
      return [...statement(m,n.trueBody,yes,path,next),...statement(m,n.falseBody,no,path,next)];
    }
    if (n.nodeType==='Return') {
      const states=e?.nodeType==='FunctionCall'?call(m,e,s,path):[s];
      return states.map(v=>({...v,exited:true}));
    }
    if (n.nodeType==='VariableDeclarationStatement') {
      const env=new Map(s.env);
      for (const d of n.declarations) if (d) env.set(d.id,value(n.initialValue));
      const states=n.initialValue?.nodeType==='FunctionCall'?call(m,n.initialValue,s,path):[s];
      return states.map(v=>({...v,env}));
    }
    if (n.nodeType==='ExpressionStatement' && e?.nodeType==='FunctionCall') return call(m,e,s,path);
    function capture(effect,slot) {
      const item={...effect,slot:slot.name,declaration:slot.value,write:ref(m,e),
        path:path.map(f=>ref(f,f.node)),tests:s.tests};
      return [{...s,effects:[...s.effects,item]}];
    }
    if (n.nodeType==='ExpressionStatement' && e?.nodeType==='UnaryOperation' && e.operator==='delete') {
      const lhs=value(e.subExpression);
      if (lhs.kind==='index' && lhs.children[0].value===books.approval)
        return capture({kind:'approval_clear',object:lhs.children[1]},lhs.children[0]);
    }
    if (n.nodeType==='ExpressionStatement' && e?.nodeType==='Assignment') {
      const lhs=value(e.leftHandSide),rhs=value(e.rightHandSide);
      if (lhs.kind==='index') {
        const [slot,key]=lhs.children;
        let effect;
        if (slot.value===books.balance && (e.operator==='-=' ||
            e.operator==='=' && rhs.value==='-' && same(lhs,rhs.children[0])))
          effect={kind:'balance_debit',holder:key,slot:slot.name};
        if (slot.value===books.approval && e.operator==='=')
          effect={kind:rhs.value===ZERO?'approval_clear':'approval_grant',object:key,grantee:rhs};
        if (effect) return capture(effect,slot);
      }
      if (e.leftHandSide.nodeType==='Identifier' && s.env.has(e.leftHandSide.referencedDeclaration)) {
        const env=new Map(s.env);
        env.set(e.leftHandSide.referencedDeclaration,e.operator==='='?rhs:symbol(m.key+'@'+e.src));
        return [{...s,env}];
      }
    }
    if (['WhileStatement','DoWhileStatement','ForStatement','TryStatement','InlineAssembly'].includes(n.nodeType)) {
      uncertain.add(n.nodeType);return [];
    }
    return [s];
  }
  function call(m,n,s,path) {
    const head=n.expression;
    if (['require','assert'].includes(head.name))
      return [truth(expr(m,n.arguments[0],s.env),s,'guard',ref(m,n))];
    const callee=ctx.target(m,head,n.arguments.length);
    if (!callee?.node.body || !ctx.chain.includes(callee.owner) || head.expression?.name==='this' ||
        ['view','pure'].includes(callee.node.stateMutability)) return [s];
    return enter(callee,n.arguments.map(a=>expr(m,a,s.env)),s,path);
  }

  const initial={env:new Map(),tests:[],effects:[]};
  const args=params(entry.node).map((p,i)=>term('parameter',p.name||'arg'+i,[],{position:i}));
  const effects = new Set();
  for (const end of enter(entry,args,initial,[])) {
    for (const effect of end.effects) effects.add(effect);
  }
  return {entry, effects:[...effects], incomplete:[...uncertain], calls};
}
function* required(x,positive=true) {
  if (x.value==='!') yield* required(x.children[0],!positive);
  else if ((positive && x.value==='&&') || (!positive && x.value==='||')) {
    for (const v of x.children) yield* required(v,positive);
  } else yield {x,positive};
}


module.exports = {analyzeEntry, ledger, parseSources, indexSources, callerContext, params, ref, term, symbol, display, same, required};
