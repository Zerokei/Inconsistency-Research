'use strict';
const {walk} = require('../73-smt-path-feasibility/ast.cjs');
const builtin=(n,name)=>n?.nodeType==='Identifier' && n.name===name &&
  (n.referencedDeclaration<0 || n.referencedDeclaration>=2**31);
const sender=n=>n?.nodeType==='MemberAccess' && n.memberName==='sender' && builtin(n.expression,'msg');
const type=n=>n?.typeDescriptions?.typeString||'';
const addr=n=>/^(?:address(?: payable)?|contract [\w.]+)$/.test(type(n));
const simple=n=>['Literal','Identifier'].includes(n?.nodeType);
function evidence(ctx,n) {
  const {path,startLine,endLine}=ctx.loc(n);
  return {path,startLine,endLine};
}
function harmless(n) {
  if (!n || n.function) return false;
  if (simple(n) || sender(n)) return true;
  if (n.nodeType==='BinaryOperation') return harmless(n.leftExpression)&&harmless(n.rightExpression);
  if (n.nodeType==='UnaryOperation') return n.operator==='!'&&harmless(n.subExpression);
  if (n.nodeType==='FunctionCall') return n.kind==='typeConversion' && n.arguments.every(harmless);
  return false;
}
function authorityAnalysis(ctx) {
  const methods=ctx.members.filter(n=>['FunctionDefinition','ModifierDefinition'].includes(n.nodeType)&&n.body);
  const guards=new Map();
  function unwrap(n,depth=0) {
    if (depth>7 || n?.nodeType!=='FunctionCall') return n;
    if (n.kind==='typeConversion' && n.arguments.length===1 && addr(n) && addr(n.arguments[0])) return unwrap(n.arguments[0],depth+1);
    const fn=ctx.dispatch(n.expression);
    if (!fn || n.arguments.length || fn.modifiers.length || !['view','pure'].includes(fn.stateMutability)) return;
    const list=fn.body.statements.filter(s=>!builtin(s.expression,'this'));
    if (list.length===1 && list[0].nodeType==='Return') return unwrap(list[0].expression,depth+1);
  }
  function predicate(n,pass=true) {
    if (!n || n.function) return;
    if (n.operator==='!') return predicate(n.subExpression,!pass);
    if (n.operator===(pass?'||':'&&')) {
      const l=predicate(n.leftExpression,pass), r=predicate(n.rightExpression,pass);
      if (l&&r) return [...l,...r];
    }
    if (n.operator!==(pass?'==':'!=')) return;
    const l=unwrap(n.leftExpression), r=unwrap(n.rightExpression);
    const identifier=sender(l)?r:sender(r)?l:null;
    const f=ctx.byId.get(identifier?.referencedDeclaration);
    if (identifier?.nodeType==='Identifier' && f?.stateVariable && addr(f) && ctx.members.includes(f)) return [f];
  }
  function plainValue(n) {
    if (harmless(n)) return true;
    if (n?.function) return false;
    if (n?.nodeType==='FunctionCall') return harmless(unwrap(n));
    if (n?.nodeType==='UnaryOperation') return n.operator==='!'&&plainValue(n.subExpression);
    return n?.nodeType==='BinaryOperation' && plainValue(n.leftExpression)&&plainValue(n.rightExpression);
  }
  function safePrefix(s,depth=0) {
    const e=s.expression;
    if (s.nodeType!=='ExpressionStatement') return false;
    if (e?.nodeType==='FunctionCall' && (builtin(e.expression,'require')||builtin(e.expression,'assert')))
      return e.arguments.every(plainValue);
    if (e?.nodeType==='FunctionCall' && !e.arguments.length && depth<5) {
      const helper=ctx.dispatch(e.expression);
      return helper && !helper.modifiers.length && helper.body.statements.every(x=>safePrefix(x,depth+1));
    }
    // An outer lock may surround the caller check. Permit only literal
    // writes to a scalar lock, never arbitrary calls or an address binding.
    if (e?.nodeType==='Assignment' && e.operator==='=' && e.leftHandSide.nodeType==='Identifier') {
      const field=ctx.byId.get(e.leftHandSide.referencedDeclaration);
      return field?.stateVariable && /^(bool|uint\d+)$/.test(type(field)) &&
        (e.rightHandSide.nodeType==='Literal' || ctx.byId.get(e.rightHandSide.referencedDeclaration)?.constant===true);
    }
    return false;
  }
  function direct(stmt) {
    const e=stmt.expression;
    if (stmt.nodeType==='ExpressionStatement' && e?.nodeType==='FunctionCall' &&
        (builtin(e.expression,'require')||builtin(e.expression,'assert')) && e.arguments.slice(1).every(simple))
      return predicate(e.arguments[0]);
    if (stmt.nodeType==='IfStatement' && !stmt.falseBody) {
      const body=stmt.trueBody.nodeType==='Block'?stmt.trueBody.statements:[stmt.trueBody];
      if (body.length===1 && ((body[0].nodeType==='RevertStatement' && body[0].errorCall.arguments.every(plainValue)) ||
          (builtin(body[0].expression?.expression,'revert') && body[0].expression.arguments.every(harmless))))
        return predicate(stmt.condition,false);
    }
  }
  function guard(m,active=new Set()) {
    if (!m?.body || active.has(m) || active.size>10) return;
    if (guards.has(m)) return guards.get(m);
    if ((m.modifiers||[]).some(mod=>!(mod.arguments||[]).every(harmless))) return;
    const next=new Set([...active,m]);
    for (const invocation of m.modifiers||[]) {
      const mod=ctx.dispatch(invocation.modifierName);
      if (mod?.nodeType!=='ModifierDefinition' || !(invocation.arguments||[]).every(harmless)) return;
      const g=guard(mod,next);
      if (g) return g;
      const stmts=mod.body.statements;
      if (stmts.filter(s=>s.nodeType==='PlaceholderStatement').length!==1 ||
          !stmts.every(s=>s.nodeType==='PlaceholderStatement'||safePrefix(s))) return;
    }
    for (const s of m.body.statements) {
      let fields=direct(s);
      if (fields) {
        const result={fields,site:evidence(ctx,s)};
        guards.set(m,result);
        return result;
      }
      const e=s.expression;
      if (s.nodeType==='ExpressionStatement' && e?.nodeType==='FunctionCall' && e.arguments.length===0) {
        const g=guard(ctx.dispatch(e.expression),next);
        if (g) return g;
      }
      if (!safePrefix(s)) return;
    }
  }

  // Solidity scalar address fields cannot be passed by storage reference.
  // Account for all syntactic writes (including tuples) and reject ways of
  // writing arbitrary slots through assembly, function pointers or libraries.
  const writers=new Map(), incoming=new Map(), librarySeen=new Set();
  let opaque=false, indexed=false;
  function inspectBody(m) {
    for (const n of walk(m)) {
      if (n.nodeType==='InlineAssembly' && (!n.AST || [...walk(n.AST)].some(y=>
        /^(sstore|tstore|delegatecall|callcode|verbatim_.*)$/.test(y.functionName?.name) ||
        y.nodeType==='YulAssignment' && y.variableNames.some(v=>/\.slot$/.test(v.name))))) opaque=true;
      if (n.nodeType==='MemberAccess' && ['delegatecall','callcode'].includes(n.memberName)) opaque=true;
      if (n.nodeType==='Assignment'||(n.nodeType==='UnaryOperation'&&['delete','++','--'].includes(n.operator))) {
        const left=n.leftHandSide||n.subExpression;
        for (const x of walk(left)) {
          const f=ctx.byId.get(x.referencedDeclaration);
          if (!f?.stateVariable || !addr(f)) continue;
          // Counting scalar occurrences in index expressions as writes is
          // conservative. It can keep a candidate in the review lane.
          if (!writers.has(f)) writers.set(f,[]);
          writers.get(f).push({method:m,site:evidence(ctx,n)});
        }
      }
      const target=ctx.byId.get(n.referencedDeclaration);
      if (target?.nodeType==='FunctionDefinition' && methods.includes(target)) {
        if (!incoming.has(target)) incoming.set(target,new Set());
        incoming.get(target).add(m);
      }
      if (n.nodeType!=='FunctionCall') continue;
      const head=n.expression;
      const targetFn=ctx.byId.get(head.referencedDeclaration);
      if (ctx.owner.get(targetFn)?.contractKind==='library') {
        if (!['private','internal'].includes(targetFn.visibility)||!targetFn.body) opaque=true;
        else if (!librarySeen.has(targetFn)) {
          librarySeen.add(targetFn);
          inspectBody(targetFn);
        }
      } else if (/^t_function_internal/.test(head.typeDescriptions?.typeIdentifier||'') &&
          !methods.includes(targetFn)) opaque=true;
    }
  }
  function proof(fn) {
    const gate=guard(fn);
    if (!gate) return;
    const fixed=f=>f.constant||f.mutability==='immutable';
    if (!gate.fields.every(fixed) && !indexed) { indexed=true; methods.forEach(inspectBody); }
    const notes=new Map();
    const note=(kind,n)=>{const s={kind,...evidence(ctx,n)};notes.set(JSON.stringify(s),s);};
    const known=new Set();
    function closed(field,ancestors=new Set()) {
      note('authority_declaration',field);
      if (fixed(field)||known.has(field)) return true;
      if (opaque || !writers.has(field)) return false;
      // An address may govern its own writers. All writers in a cycle must
      // still pass, including public setters and any reachable internal path.
      if (ancestors.has(field)) return true;
      const path=new Set([...ancestors,field]);
      function protectedWriter(m,visited=new Set()) {
        if (m.kind==='constructor'||m.isConstructor) {note('constructor',m);return true;}
        const g=guard(m);
        if (g && g.fields.every(f=>closed(f,path))) {
          notes.set(JSON.stringify(g.site),{kind:'writer_guard',...g.site});
          return true;
        }
        if (!['private','internal'].includes(m.visibility)||m.nodeType!=='FunctionDefinition'||visited.has(m)||
            methods.some(other=>other!==m && other.name===m.name && other.nodeType===m.nodeType) ||
            !incoming.get(m)?.size) return false;
        return [...incoming.get(m)].every(parent=>protectedWriter(parent,new Set([...visited,m])));
      }
      const ok=writers.get(field).every(w=>{
        notes.set(JSON.stringify(w.site),{kind:'authority_write',...w.site});
        return protectedWriter(w.method);
      });
      // Only cache a complete root proof; a completed subcycle may depend on
      // an ancestor whose other writers have not yet been checked.
      if (ok && !ancestors.size) known.add(field);
      return ok;
    }
    if (gate.fields.every(f=>closed(f))) return {kind:'configured_caller',check:gate.site,
      fields:[...new Set(gate.fields.map(f=>f.name))],evidence:[...notes.values()]};
  }
  return proof;
}
module.exports={authorityAnalysis,builtin,sender,evidence,type};
