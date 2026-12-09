'use strict';
const {walk} = require('../73-smt-path-feasibility/ast.cjs');

const type = n => n?.typeDescriptions?.typeString || '';
const builtin = (n,name) => n?.nodeType === 'Identifier' && n.name === name &&
  (n.referencedDeclaration < 0 || n.referencedDeclaration >= 2 ** 31);
const routine = n => ['FunctionDefinition','ModifierDefinition'].includes(n.nodeType);
const addressField = n => /^(address( payable)?|contract [\w.]+)$/.test(type(n));
const sameSite = (a,b) => a.path === b.path && a.start === b.start && a.end === b.end;

function receiverAnalysis(view, chain) {
  const members = chain.flatMap(c => c.nodes);
  const fields = new Map(members.filter(n => n.stateVariable).map(n => [n.id,n]));
  const methods = members.filter(routine);
  const byId = new Map(methods.map(n => [n.id,n]));
  function resolved(head) {
    if (!['Identifier','IdentifierPath'].includes(head?.nodeType)) return;
    const callee = byId.get(head.referencedDeclaration);
    if (callee?.body && (callee.visibility === 'private' ||
        methods.filter(n => n.nodeType === callee.nodeType && n.name === callee.name).length === 1)) return callee;
  }
  function loc(n) {
    const {path,startLine,endLine} = view.location(n);
    return {path,startLine,endLine};
  }

  // Only inline zero-argument, single-return functions with exact local dispatch.
  function value(n,depth=0) {
    if (depth > 6 || !n) return;
    if (n.nodeType === 'FunctionCall' && n.arguments.length === 1 && n.kind === 'typeConversion' &&
        addressField(n) && addressField(n.arguments[0])) return value(n.arguments[0],depth+1);
    if (n.nodeType !== 'FunctionCall' || n.arguments.length) return n;
    const fn = resolved(n.expression);
    if (!fn || fn.modifiers.length || fn.body.statements.length !== 1) return;
    const stmt = fn.body.statements[0];
    if (stmt.nodeType === 'Return') return value(stmt.expression,depth+1);
  }
  const sender = n => n?.memberName === 'sender' && builtin(n.expression,'msg');
  function predicate(n,pass) {
    n = value(n);
    if (n?.nodeType === 'UnaryOperation' && n.operator === '!') return predicate(n.subExpression,!pass);
    if (n?.nodeType === 'BinaryOperation' && !n.function && n.operator === (pass ? '==' : '!=')) {
      const l = value(n.leftExpression), r = value(n.rightExpression);
      const other = sender(l) ? r : sender(r) ? l : null;
      const field = other?.nodeType === 'Identifier' && fields.get(other.referencedDeclaration);
      if (field && addressField(field)) return {field,kind:'address'};
    }
    const indexed = n?.nodeType === 'MemberAccess' ? n.expression : n;
    if (pass && indexed?.nodeType === 'IndexAccess' && type(n) === 'bool' && sender(value(indexed.indexExpression))) {
      const field = fields.get(indexed.baseExpression.referencedDeclaration);
      if (field && field.typeName?.nodeType === 'Mapping') return {field,kind:'membership'};
    }
  }
  function firstGate(method,depth=0) {
    if (depth > 6 || !method?.body) return;
    if (method.modifiers?.length) {
      // An outer modifier can run its own code, even if an inner modifier rejects.
      const outer = method.modifiers[0];
      if (method.modifiers.some(m => m.arguments?.length)) return;
      const mod = resolved(outer.modifierName);
      if (mod?.nodeType === 'ModifierDefinition') return firstGate(mod,depth+1);
      return;
    }
    const s = method.body.statements[0];
    if (!s) return;
    const call = s.expression;
    let check;
    if (s.nodeType === 'ExpressionStatement' && call?.nodeType === 'FunctionCall') {
      if ((builtin(call.expression,'require') || builtin(call.expression,'assert')) &&
          call.arguments.slice(1).every(n => n.nodeType === 'Literal')) check = predicate(call.arguments[0],true);
      else if (!call.arguments.length) return firstGate(resolved(call.expression),depth+1);
    } else if (s.nodeType === 'IfStatement' && !s.falseBody) {
      const b = s.trueBody;
      const deny = b.nodeType === 'Block' && b.statements.length === 1 ? b.statements[0] : b;
      if (deny.nodeType === 'RevertStatement' || builtin(deny.expression?.expression,'revert'))
        check = predicate(s.condition,false);
    }
    if (check) return {...check,check:loc(s)};
  }
  const parents = new Map(), callers = new Map(), guards = new Map(), writes = new Map(), escapes = new Set();
  const definitions = new Map(view.tree.nodes.flatMap(c=>c.nodes || []).filter(routine).map(n=>[n.id,n]));
  const pureCache = new Map();
  // Solc types plus a concrete body. Close over nested pure library calls;
  // opaque assembly and dynamic dispatch are kept out of this exception.
  function closedPure(id,seen=new Set()) {
    if (pureCache.has(id)) return pureCache.get(id);
    const fn=definitions.get(id);
    if (!fn?.body || fn.stateMutability!=='pure' || fn.virtual || fn.modifiers.length ||
        seen.has(id) || seen.size>8) return false;
    const ok=[...walk(fn.body)].every(n=>{
      if (n.nodeType==='InlineAssembly' || n.function) return false;
      if (n.nodeType!=='FunctionCall' || n.kind==='typeConversion') return true;
      return ['require','assert','revert'].some(name=>builtin(n.expression,name)) ||
        (n.expression?.typeDescriptions?.typeIdentifier?.startsWith('t_function_internal_pure') &&
          closedPure(n.expression.referencedDeclaration,new Set([...seen,id])));
    });
    pureCache.set(id,ok);
    return ok;
  }
  let opaque = false;
  for (const method of methods) {
    guards.set(method,firstGate(method));
    for (const n of walk(method)) {
      for (const child of Object.values(n).flat()) if (child?.nodeType) parents.set(child,n);
      const p = parents.get(n);
      if (n.nodeType === 'InlineAssembly') {
        if (!n.AST || n.externalReferences?.some(ref=>ref.isSlot) ||
            [...walk(n.AST)].some(y => (y.nodeType === 'YulFunctionCall' &&
              /^(sstore|tstore|delegatecall|callcode|verbatim_.*)$/.test(y.functionName.name)) ||
              (y.nodeType==='YulAssignment' && y.variableNames.some(v=>v.name.endsWith('.slot'))))) opaque = true;
      }
      if (n.nodeType === 'FunctionCall') {
        const t = n.expression?.typeDescriptions?.typeIdentifier || '';
        if (/delegatecall|barecallcode/.test(t) ||
          ((t.startsWith('t_function_internal') || t.includes('bound_to')) && !byId.has(n.expression.referencedDeclaration) &&
            !closedPure(n.expression.referencedDeclaration))) opaque = true;
      }
      if (n.nodeType === 'MemberAccess' && ['delegatecall','callcode'].includes(n.memberName)) opaque = true;
      const target = byId.get(n.referencedDeclaration);
      if (target) {
        if (!callers.has(target)) callers.set(target,[]);
        callers.get(target).push({method,valid:p?.nodeType==='FunctionCall' && p.expression===n && resolved(n)===target});
      }
      const field = fields.get(n.referencedDeclaration);
      if (!field) continue;
      let top = n, use = p;
      while (use && ((use.nodeType === 'IndexAccess' && use.baseExpression === top) ||
            (use.nodeType === 'MemberAccess' && use.expression === top) ||
            (use.nodeType === 'TupleExpression' && use.components.includes(top)))) {
        top=use; use=parents.get(top);
      }
      if ((use?.nodeType==='Assignment' && use.leftHandSide===top) ||
          (use?.nodeType==='UnaryOperation' && ['++','--','delete'].includes(use.operator))) {
        if (!writes.has(field)) writes.set(field,[]);
        writes.get(field).push({method,site:loc(use)});
      } else if (/^mapping\b|\bstorage (ref|pointer)\b/.test(type(top))) escapes.add(field);
    }
  }
  // Reject any path which permits a direct caller outside the configured set
  // to change its membership. The zero default of an unset address admits no
  // ordinary sender. Setters can therefore depend on another protected field.
  function protectedWriter(method,trusted,seen=new Set(),record=()=>{}) {
    if (method.kind === 'constructor' || method.isConstructor) {
      record({kind:'constructor',...loc(method)});
      return true;
    }
    const guard = guards.get(method);
    if (guard && trusted.has(guard.field)) {
      record({kind:'writer_guard',field:guard.field.name,...guard.check},guard.field);
      return true;
    }
    if (method.nodeType !== 'FunctionDefinition' || !['internal','private'].includes(method.visibility) ||
        seen.has(method) || (method.visibility!=='private' &&
          methods.filter(n=>n.name===method.name && n.nodeType===method.nodeType).length!==1)) return false;
    const incoming = callers.get(method) || [];
    return incoming.length>0 && incoming.every(edge => edge.valid &&
      protectedWriter(edge.method,trusted,new Set([...seen,method]),record));
  }
  const fixed = f => f.constant || f.mutability==='immutable';
  const trusted = new Set([...fields.values()].filter(f => (addressField(f) || f.typeName?.nodeType==='Mapping') &&
    (fixed(f) || (!opaque && !escapes.has(f) && writes.has(f)))));
  for (let before=-1;before!==trusted.size;) {
    before=trusted.size;
    for (const field of trusted) if (!fixed(field) &&
      !writes.get(field).every(w => protectedWriter(w.method,trusted))) trusted.delete(field);
  }
  return method => {
    const gate = guards.get(method);
    if (!gate) return {lane:'review',reason:'no_supported_entry_guard'};
    const {field,kind,check} = gate;
    const authority = {kind,field:field.name,check,declaration:loc(field),
      writes:(writes.get(field)||[]).map(w=>({...w.site,writer:w.method.name||w.method.kind}))};
    if (!trusted.has(field)) {
      const reason=opaque?'configuration_analysis_incomplete':escapes.has(field)?'configuration_reference_unresolved':
        'configuration_writers_unproven';
      return {lane:'review',reason,authority};
    }
    if (kind==='membership') return {lane:'review',reason:'role_scope_needs_review',authority};
    const evidence=new Map(), visited=new Set();
    function explain(f) {
      if (visited.has(f)) return;
      visited.add(f);
      for (const w of writes.get(f)||[]) {
        const item={kind:'field_write',field:f.name,...w.site};
        evidence.set(JSON.stringify(item),item);
        protectedWriter(w.method,trusted,new Set(),(fact,dependency)=>{
          evidence.set(JSON.stringify(fact),fact);
          if (dependency) explain(dependency);
        });
      }
    }
    explain(field);
    authority.configurationEvidence=[...evidence.values()];
    return {lane:'defer',reason:'protected_configured_sender',authority};
  };
}

function makeGate(views) {
  const cache = new Map();
  return row => {
    const v=views.find(v=>v.path===row.receiverDeclaration.path);
    const unknown = reason => ({lane:'review',reason});
    if (v?.mode!=='typed' || v.path!==row.entry.path) return unknown('receiver_type_or_source_unresolved');
    const contracts=v.tree.nodes.filter(n=>n.nodeType==='ContractDefinition');
    const rc=contracts.find(n=>n.name===row.receiver && v.location(n).start===row.receiverDeclaration.start);
    if (!rc || rc.contractKind!=='contract' || !v.production(rc)) return unknown('receiver_unresolved');
    const chain=rc.linearizedBaseContracts?.map(id=>contracts.find(c=>c.id===id));
    if (!chain?.length || chain.some(c=>!c)) return unknown('inheritance_unresolved');
    const method=chain.flatMap(c=>c.nodes).find(n=>n.nodeType==='FunctionDefinition' &&
      n.body && sameSite(v.location(n),row.entry));
    if (!method || !v.production(method) || method.kind!=='function' ||
        !['public','external'].includes(method.visibility)) return unknown('entry_unresolved');
    const owner=chain.find(c=>c.nodes.includes(method));
    if (chain.slice(0,chain.indexOf(owner)).some(c=>c.nodes.some(n=>n.nodeType==='FunctionDefinition' &&
        n.name===method.name))) return unknown('entry_dispatch_unresolved');
    if (!cache.has(rc)) cache.set(rc,receiverAnalysis(v,chain));
    return cache.get(rc)(method);
  };
}
module.exports={makeGate};
