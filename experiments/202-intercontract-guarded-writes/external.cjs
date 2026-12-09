// Conditional effects of one typed call through a persistent contract reference.
'use strict';
const {walk} = require('../73-smt-path-feasibility/ast.cjs');
const {callerContext, params, summarize} = require('../146-chiral-path-retrieval/graph.cjs');

const start = n => Number(n.src.split(':')[0]);
const anchor = (m, node=m.node) => ({method:m.sig, unit:m.loc.path, line:m.view.location(node).startLine});
const sender = 'entry.caller';
const pool = 'entry.contract';
const slot = i => 'arg' + i;
const addressParam = p => p?.typeName?.name === 'address';
const stateChanging = m => !['pure','view'].includes(m.node.stateMutability) && !m.node.constant;

function value(node, env) {
  if (node?.nodeType === 'Identifier') return env.get(node.name);
  if (node?.nodeType === 'MemberAccess' && node.expression.name === 'msg' && node.memberName === 'sender') return sender;
}

function aliasesAt(env, stmt) {
  for (const decl of stmt.declarations || []) {
    if (decl) env.set(decl.name, stmt.declarations.length === 1 ? value(stmt.initialValue,env) : undefined);
  }
  // Any reassignment invalidates an alias, including conditional writes.
  for (const n of walk(stmt))
    if (n.nodeType === 'Assignment' && n.leftHandSide.nodeType === 'Identifier') env.delete(n.leftHandSide.name);
}

function callerEqual(expr, env, negated=false) {
  if (expr?.operator !== (negated ? '!=' : '==')) return;
  const sides = [value(expr.leftExpression,env),value(expr.rightExpression,env)];
  if (sides.includes(sender)) return sides.find(x => /^arg\d+$/.test(x || ''));
}

function argumentMap(method, actual) {
  return new Map(params(method.node).map((p,i) => [p.name,actual[i]]));
}

// Only checks that must execute before the selected statement can certify a reference.
// Straight-line internal guard helpers retain their calling context.
function guardPrefix(ctx, method, env, limit, seen=new Set()) {
  if (seen.has(method) || !method.node.body) return [];
  const next = new Set(seen).add(method), guards = [];
  const scanCall = (target, args) => {
    if (target?.node.body)
      guards.push(...guardPrefix(ctx,target,argumentMap(target,args.map(a=>value(a,env))),Infinity,next));
  };
  for (const mod of method.node.modifiers || [])
    scanCall(ctx.target(method,mod.modifierName,(mod.arguments || []).length,true),mod.arguments || []);
  for (const stmt of method.node.body.statements) {
    if (start(stmt) >= limit || stmt.nodeType === 'PlaceholderStatement') break;
    const call = stmt.expression;
    let key;
    if (call?.nodeType === 'FunctionCall') {
      if (['require','assert'].includes(call.expression.name)) key = callerEqual(call.arguments[0],env);
      else if (call.expression.nodeType === 'Identifier')
        scanCall(ctx.target(method,call.expression,call.arguments.length),call.arguments);
    }
    if (stmt.nodeType === 'IfStatement' && !stmt.falseBody) {
      const arm = stmt.trueBody;
      const rejection = arm.nodeType === 'Block' && arm.statements.length === 1 ? arm.statements[0] : arm;
      if (rejection.nodeType === 'RevertStatement' || rejection.expression?.expression?.name === 'revert')
        key = callerEqual(stmt.condition,env,true);
    }
    if (key) guards.push({key,...anchor(method,stmt)});
    if ([...walk(stmt)].some(n=>['Return','InlineAssembly','PlaceholderStatement'].includes(n.nodeType))) break;
    aliasesAt(env,stmt);
  }
  return guards;
}

function mappingDepth(node) {
  return node?.nodeType === 'Mapping' ? 1 + mappingDepth(node.valueType) : 0;
}

function remoteWrites(ctx, method, bindings, path=[], seen=new Set()) {
  if (seen.has(method)) return [];
  const next = new Set(seen).add(method);
  const trace = [...path,anchor(method)];
  const {buckets,edges} = summarize(ctx,method,bindings);
  const fields = new Map(ctx.chain.flatMap(c=>[...c.fields.values()].map(f=>[ctx.storageId+'/'+f.key,f])));
  const writes = [];
  const nodes = new Map([...walk(method.node.body)].map(n=>[start(n),n]));
  for (const {f,at} of buckets) for (const id of f.write) {
    const decl = fields.get(id);
    const depth = mappingDepth(decl?.node.typeName);
    if (!depth) continue;
    for (const cell of f.cells) {
      if (!cell.startsWith(id+'[')) continue;
      const tail = cell.slice(id.length);
      const keys = [...tail.matchAll(/\[([^\[\]]+)\]/g)].map(m=>m[1]);
      if (keys.length !== depth || !keys.every(k=>/^arg\d+$/.test(k) || k === pool)) continue;
      const leaf = tail.slice(keys.map(k=>'['+k+']').join('').length);
      if (!leaf && [...f.cells].some(c=>c.startsWith(cell+'.'))) continue;
      writes.push({field:decl.node.name, declaration:decl.key, keys, leaf, trace, write:anchor(method,nodes.get(at))});
    }
  }
  for (const edge of edges) {
    if (edge.context !== ctx || edge.callee.node.nodeType !== 'FunctionDefinition' ||
        edge.callee.owner?.node.contractKind === 'library' || !edge.args.some(([k,v])=>k==='@sender' && v===pool)) continue;
    writes.push(...remoteWrites(ctx,edge.callee,new Map(edge.args),trace,next));
  }
  return writes;
}

function returns(method) {
  return method.node.returnParameters.parameters.map(p=>p.typeDescriptions?.typeString).join(',');
}

function externalFacts(ctx, method, runtimes, diagnostics) {
  const facts = [];
  const formals = params(method.node);
  const env = argumentMap(method,formals.map((_,i)=>slot(i)));
  for (const stmt of method.node.body.statements) {
    for (const call of walk(stmt)) {
      if (call.nodeType !== 'FunctionCall' || call.expression.nodeType !== 'MemberAccess') continue;
      const head = call.expression;
      if (head.expression.nodeType !== 'Identifier') continue;
      const field = ctx.index.ref(method.view,head.expression.referencedDeclaration);
      const api = ctx.index.ref(method.view,head.referencedDeclaration);
      if (!field?.node.stateVariable || !api?.sig || !stateChanging(api) ||
          !ctx.chain.includes(field.owner) || !['interface','contract'].includes(api.owner?.node.contractKind)) continue;
      const apiMethods = ctx.index.lineage(api.owner).flatMap(c=>c.methods).filter(m=>
        m.node.nodeType==='FunctionDefinition' && ['external','public'].includes(m.node.visibility) && stateChanging(m));
      const choices = runtimes.filter(other=>other.entries.has(api.sig) && apiMethods.every(m=>other.entries.has(m.sig) &&
        returns(other.entries.get(m.sig)) === returns(m)));
      if (choices.length !== 1) {
        diagnostics.add(field.node.name+'.'+api.sig+' ('+choices.length+' implementations)');
        continue;
      }
      const target = choices[0], callee = target.entries.get(api.sig);
      const actual = call.arguments.map(a=>value(a,env) || '?');
      const bindings = argumentMap(callee,actual);
      bindings.set('@sender',pool);
      const guards = guardPrefix(ctx,method,argumentMap(method,formals.map((_,i)=>slot(i))),start(stmt));
      const writes = remoteWrites(target,callee,bindings);
      for (const w of writes) {
        for (const [i,k] of w.keys.entries()) {
          if (!/^arg\d+$/.test(k) || !addressParam(formals[Number(k.slice(3))])) continue;
          if (!w.keys.every((key,j)=>i===j || key === pool)) continue;
          const pattern = w.keys.map((key,j)=>i===j ? 'holder' : key);
          const identity = [field.key,target.runtime.key,w.declaration,...pattern].join('|');
          const fact = {identity,subject:formals[Number(k.slice(3))].name,guard:guards.find(g=>g.key===k),
            receiver:field.node.name,implementation:target.runtime.node.name,field:w.field,
            keyPattern:pattern,call:{...anchor(method,call),offset:start(stmt)},trace:w.trace,write:w.write,member:w.leaf};
          if (!facts.some(x=>x.identity===identity && x.call.line===fact.call.line &&
              x.subject===fact.subject && x.guard?.line===fact.guard?.line)) facts.push(fact);
        }
      }
    }
    aliasesAt(env,stmt);
  }
  return facts;
}

function rankedExternal(ctx, methods, runtimes) {
  const diagnostics = new Set();
  const summaries = methods.map(m => {
    if (m.view.mode !== 'typed') {
      diagnostics.add(m.loc.path + ': type information unavailable for external dispatch');
      return [];
    }
    return externalFacts(ctx,m,runtimes,diagnostics);
  });
  const internalEdges = new Map();
  function descendants(entry) {
    const seen = new Set(), stack = [entry];
    while (stack.length) {
      const method = stack.pop();
      if (seen.has(method)) continue;
      seen.add(method);
      if (!internalEdges.has(method)) {
        const {edges}=summarize(ctx,method,new Map());
        internalEdges.set(method,edges.filter(e=>e.context===ctx &&
          e.args.some(([k,v])=>k==='@sender' && v==='msg.sender')).map(e=>e.callee));
      }
      stack.push(...internalEdges.get(method));
    }
    return seen;
  }
  const reachable = methods.map((m,i)=>summaries[i].length ? descendants(m) : new Set());
  const ranked = [];
  for (const [i,targets] of summaries.entries()) for (const [j,references] of summaries.entries()) {
    if (!targets.length || !references.length || reachable[i].has(methods[j]) || reachable[j].has(methods[i])) continue;
    const evidence = [];
    for (const a of targets) for (const b of references) {
      if (a.identity!==b.identity || a.guard || !b.guard) continue;
      evidence.push({a,b,obligation:'caller == '+a.subject});
    }
    if (!evidence.length) continue;
    const numeric = method => params(method.node).filter(p=>/^u?int\d*$/.test(p.typeName?.name))
      .map(p=>p.name).filter(Boolean);
    const peerUnits = numeric(methods[j]);
    ranked.push({a:methods[i].sig,b:methods[j].sig,kind:'external-holder',
      sameNumericParameter:numeric(methods[i]).some(n=>peerUnits.includes(n)),evidence});
  }
  ranked.sort((a,b)=>Number(b.sameNumericParameter)-Number(a.sameNumericParameter));
  return {ranked,unresolved:[...diagnostics].sort()};
}

module.exports={rankedExternal};
