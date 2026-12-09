'use strict';

// A-only analysis. Declaration identities, dispatch and source locations come from the compiler.
const fs = require('node:fs');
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
  const evidence = new Map(), uncertain = new Set();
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
      return term('standard',fn.sig,args,{at});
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
    if (n.nodeType==='ExpressionStatement' && e?.nodeType==='Assignment') {
      const lhs=value(e.leftHandSide),rhs=value(e.rightHandSide);
      if (lhs.kind==='index') {
        const [slot,key]=lhs.children;
        let effect;
        if (slot.value===books.balance && (e.operator==='-=' ||
            e.operator==='=' && rhs.value==='-' && same(lhs,rhs.children[0])))
          effect={kind:'balance_debit',holder:key,slot:slot.name};
        if (slot.value===books.approval && e.operator==='=' && rhs.value!==ZERO)
          effect={kind:'approval_grant',object:key,grantee:rhs,slot:slot.name};
        if (effect) return [{...s,effects:[...s.effects,{...effect,write:ref(m,e),path:path.map(f=>ref(f,f.node))}]}];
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
  for (const s of enter(entry,args,initial,[])) for (const ef of s.effects) {
    for (const row of match(ef,s.tests)) evidence.set(JSON.stringify(row),row);
  }
  return {signature:entry.sig,location:ref(entry,entry.node),witnesses:[...evidence.values()],incomplete:[...uncertain]};
}

function* parts(x) {yield x;for (const c of x.children) yield* parts(c);}

// Simplify only identities supported on the selected delegated debit or nonzero grant branch.
function simplify(x, holder, grantee) {
  const args=x.children.map(v=>simplify(v,holder,grantee));
  const [a,b]=args;
  const bool=v=>symbol(String(v));
  if (['==','!='].includes(x.value)) {
    const names=[display(a),display(b)];
    if (same(a,b)) return bool(x.value==='==');
    if ((names.includes(CALLER) && names.includes(display(holder))) ||
        (grantee && names.includes(ZERO) && names.includes(display(grantee)))) return bool(x.value==='!=');
  }
  if (x.value==='!') {
    if (['true','false'].includes(a.value)) return bool(a.value==='false');
    if (a.value==='!') return a.children[0];
  }
  if (x.value==='&&' || x.value==='||') {
    const and=x.value==='&&', yes=and?'true':'false',no=and?'false':'true';
    if (args.some(v=>v.value===no)) return symbol(no);
    if (a.value===yes) return b;
    if (b.value===yes) return a;
  }
  return {...x,children:args};
}

function* required(x,positive=true) {
  if (x.value==='!') yield* required(x.children[0],!positive);
  else if ((positive && x.value==='&&') || (!positive && x.value==='||')) {
    for (const v of x.children) yield* required(v,positive);
  } else yield {x,positive};
}

function* match(effect,tests) {
  const caller=symbol(CALLER);
  for (const t of tests) for (const auth of parts(t.x)) {
    if (auth.kind!=='standard' || !same(auth.children[1],caller)) continue;
    const holder=auth.children[0];
    if (effect.kind==='balance_debit') {
      if (auth.value!=='allowance(address,address)' || !same(holder,effect.holder) || holder.kind!=='parameter') continue;
    } else if (auth.value!=='isApprovedForAll(address,address)' || holder.value!=='ownerOf(uint256)' ||
               !same(holder.children[0],effect.object) || effect.grantee.kind!=='parameter') continue;
    const facts=tests.map(v=>({...v,x:simplify(v.x,holder,effect.grantee)}));
    const literals=facts.flatMap(v=>[...required(v.x)].map(l=>({...l,test:v})));
    const positives=new Set(literals.filter(l=>l.positive).map(l=>display(l.x)));
    if (literals.some(l=>l.positive?l.x.value==='false':l.x.value==='true'||positives.has(display(l.x)))) continue;
    const delegated=literals.find(l=>l.positive && (same(l.x,auth) ||
        l.x.value==='>=' && same(l.x.children[0],auth) && l.test.reason==='guard'));
    if (!delegated) continue;
    for (const l of literals) {
      const p=l.x;
      if (l.test.reason!=='guard' || p.kind!=='policy' || !same(p.subject,caller)) continue;
      // Keep the entry pending if a residual compound may enforce the same policy on H.
      if (literals.some(f=>[...parts(f.x)].some(v=>v.kind==='policy' && v.policy===p.policy && same(v.subject,holder)))) continue;
      yield {effect:effect.kind,record:effect.slot,holder:display(holder),caller:CALLER,
        delegation:auth.value,delegation_at:auth.at,delegation_guard:delegated.test.where,policy:p.predicate,policy_identity:p.policy,
        required_value:l.positive,policy_at:p.at,policy_lookup:p.lookup,
        policy_arguments:p.children.map(a=>a.name||display(a)),
        checked_subjects:[...new Set(literals.filter(f=>f.x.policy===p.policy && f.positive===l.positive).map(f=>display(f.x.subject)))],write:effect.write,write_path:effect.path,
        ...(effect.grantee?{grant_when_nonzero:display(effect.grantee),object:display(effect.object)}:{})};
    }
  }
}

function select(units) {
  const {views,unresolved}=parseSources(units);
  if (unresolved.length || views.some(v=>v.mode!=='typed')) throw Error('Complete typed AST required');
  const index=indexSources(views);
  return index.roots.filter(r=>r.node.fullyImplemented!==false &&
    !r.methods.some(m=>/^test(?:[A-Z_]|$)/.test(m.node.name||'')) &&
    !/^(?:Mock|Test|Harness|Exploit)(?:[A-Z_]|$)/.test(r.node.name)).map(r=>{
    const ctx=callerContext(r,index),books={balance:ledger(ctx,'balanceOf(address)'),approval:ledger(ctx,'getApproved(uint256)')};
    const methods=[...ctx.entries.values()].filter(m=>!['view','pure'].includes(m.node.stateMutability)&&!m.node.constant);
    return {contract:r.node.name,entries:methods.map(m=>analyzeEntry(ctx,m,books))};
  });
}
if (require.main===module) process.stdout.write(JSON.stringify(select(JSON.parse(fs.readFileSync(0,'utf8'))))+'\n');
module.exports={select};
