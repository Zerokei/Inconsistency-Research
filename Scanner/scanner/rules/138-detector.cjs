'use strict';
const { walk } = require('./73-ast.cjs');
const { Encoding, invert, solve, both, addressForm } = require('./138-proof.cjs');

const callName = n => n?.expression?.memberName || n?.expression?.name || '';
function builtin(n,name) {
  return n?.nodeType === 'FunctionCall' && n.expression?.nodeType === 'Identifier' &&
    n.expression.name === name && (n.expression.referencedDeclaration === undefined ||
    n.expression.referencedDeclaration < 0 || n.expression.typeDescriptions?.typeIdentifier?.startsWith('t_function_'+name));
}
function reverts(n) {
  if (n?.nodeType === 'Block') return n.statements.length === 1 && reverts(n.statements[0]);
  return n?.nodeType === 'RevertStatement' || n?.nodeType === 'Throw' || builtin(n?.expression,'revert');
}
function hasCaller(n) {
  return [...walk(n)].some(x=>(x.nodeType === 'MemberAccess' && x.expression.name === 'msg' && x.memberName === 'sender') ||
    (x.nodeType === 'FunctionCall' && ['_msgSender','msgSender'].includes(callName(x))));
}
function changesState(n) {
  return [...walk(n)].some(x=>(x.nodeType==='FunctionCall' && !addressForm(x)) ||
    ['Assignment','InlineAssembly','PlaceholderStatement','TryStatement'].includes(x.nodeType) ||
    (x.nodeType === 'UnaryOperation' && ['++','--','delete'].includes(x.operator)));
}
function collect(views) {
  const defs = [], contexts = [];
  for (const view of views) {
    const byId = new Map([...walk(view.tree)].map(n=>[n.id,n]));
    for (const contract of view.tree.nodes.filter(n=>n.nodeType === 'ContractDefinition')) {
      const item = {view,contract,byId};
      contexts.push(item);
      for (const n of contract.nodes) if (['FunctionDefinition','ModifierDefinition'].includes(n.nodeType))
        defs.push({...item,fn:n});
    }
  }
  return {defs,contexts};
}
function resolver(site,contexts) {
  const locals = [...walk(site.fn)].filter(n=>n.nodeType === 'VariableDeclaration');
  const fields = contexts.filter(c=>c.view===site.view).flatMap(c=>c.contract.nodes.filter(n=>n.nodeType==='VariableDeclaration'));
  return n => {
    if (site.byId.has(n.referencedDeclaration)) return site.byId.get(n.referencedDeclaration);
    if (site.view.mode === 'typed') return site.view.declarations?.get(n.referencedDeclaration);
    // Syntax fallback for unambiguous function-local names and unique same-contract fields.
    const local = locals.filter(d=>d.name===n.name);
    if (local.length) return local.length === 1 ? local[0] : null;
    const named = fields.filter(d=>d.name===n.name);
    return named.length === 1 && site.contract.nodes.includes(named[0]) ? named[0] : null;
  };
}
function helperMatches(expr,defs) {
  return defs.filter(d=>d.fn.nodeType === 'FunctionDefinition' && d.fn.name === callName(expr) &&
    d.fn.parameters.parameters.length === expr.arguments.length);
}
function ignoredPredicate(expr,defs) {
  if (!hasCaller(expr)) return false;
  if (expr.nodeType === 'FunctionCall') return helperMatches(expr,defs).some(d=>
    d.fn.returnParameters?.parameters.length === 1 && d.fn.returnParameters.parameters[0].typeName?.name === 'bool');
  return expr.typeDescriptions?.typeString === 'bool' ||
    (expr.nodeType === 'BinaryOperation' && ['==','!=','&&','||'].includes(expr.operator)) ||
    expr.nodeType === 'IndexAccess';
}
function detect(views) {
  const {defs,contexts} = collect(views);
  const queries = [], checks = [], candidates = new Map();
  const counts = {modifiers:0,require:0,ifRevert:0,ignoredIdentity:0,unsupported:0,proved:0,
    conditionalRedundancies:0,unreachableLocalDomain:0,unknown:0};
  function add(site,node,reason) {
    const key = site.view.path+':'+(site.fn.nodeType==='ModifierDefinition' ? site.fn.src : node.src);
    if (!candidates.has(key)) candidates.set(key,{site,checks:[]});
    candidates.get(key).checks.push({node,reason});
  }
  for (const site of defs) {
    const {fn,view} = site;
    if (!fn.body || !view.production(fn)) continue;
    const modifier = fn.nodeType === 'ModifierDefinition';
    if (modifier) counts.modifiers++;
    const decl = resolver(site,contexts);
    function query(node,cond,rejectWhen,prior,kind) {
      counts[kind]++;
      const enc = new Encoding(decl), guard = enc.predicate(cond);
      if (!guard) { counts.unsupported++; return; }
      const domain = prior.map(([p,positive])=>{
        const v = enc.predicate(p);
        return v && both(v.defined,positive ? v.value : invert(v.value));
      }).filter(Boolean);
      // Passing requires both successful evaluation and the continuing branch.
      const reject = invert(both(guard.defined,rejectWhen ? invert(guard.value) : guard.value));
      const base = {declarations:enc.declarations(),reject,domain:[]};
      const unconditional = queries.push(base)-1;
      const conditional = domain.length ? queries.push({...base,domain})-1 : unconditional;
      checks.push({site,node,unconditional,conditional});
    }
    function scan(n,prior=[]) {
      if (!n) return [];
      if (n.nodeType === 'Block' || n.nodeType === 'UncheckedBlock') {
        let before = prior;
        for (const stmt of n.statements) before = scan(stmt,before);
        return before;
      }
      if (n.nodeType === 'IfStatement') {
        if (reverts(n.trueBody)) query(n,n.condition,true,prior,'ifRevert');
        if (reverts(n.falseBody)) query(n,n.condition,false,prior,'ifRevert');
        const stable = !changesState(n.condition), prefix = stable ? prior : [];
        scan(n.trueBody,stable ? [...prefix,[n.condition,true]] : []);
        scan(n.falseBody,stable ? [...prefix,[n.condition,false]] : []);
        if (stable && reverts(n.trueBody) && !n.falseBody) return [...prior,[n.condition,false]];
        return [];
      }
      if (n.nodeType === 'ExpressionStatement') {
        const expr = n.expression;
        if (builtin(expr,'require') && expr.arguments.length) {
          const cond = expr.arguments[0];
          query(n,cond,false,prior,'require');
          return expr.arguments.every(a=>!changesState(a)) ? [...prior,[cond,true]] : [];
        }
        if (modifier && ignoredPredicate(expr,defs)) {
          counts.ignoredIdentity++; add(site,n,'unused_identity_value');
        }
      }
      // Loop iterations and try/catch arms do not share a straight-line domain.
      if (['ForStatement','WhileStatement','DoWhileStatement'].includes(n.nodeType)) scan(n.body,[]);
      if (n.nodeType === 'TryStatement') for (const clause of n.clauses) scan(clause.block,[]);
      if (['Break','Continue','Return','Throw','RevertStatement'].includes(n.nodeType)) return [];
      return changesState(n) ? [] : prior;
    }
    scan(fn.body);
  }
  const answers = solve(queries);
  for (const c of checks) {
    const a = answers[c.unconditional], local = answers[c.conditional];
    if (local.domain === 'unsat') {counts.unreachableLocalDomain++;continue;}
    if (local.domain === 'unknown' || local.rejection === 'unknown') {counts.unknown++;continue;}
    if (a.rejection === 'unsat') {counts.proved++;add(c.site,c.node,'unsatisfiable_rejection');}
    else if (local.rejection === 'unsat') {counts.conditionalRedundancies++;add(c.site,c.node,'prefix_implies_continuation');}
  }
  return {defs,contexts,candidates:[...candidates.values()],counts};
}
module.exports = {detect,collect,helperMatches,callName};
