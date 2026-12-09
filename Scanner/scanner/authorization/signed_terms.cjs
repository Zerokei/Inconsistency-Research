'use strict';
// Only compiler primitives and the encoded operation define a signed instruction.
const {walk}=require('../rules/73-ast.cjs');
const {signature}=require('../rules/218-model.cjs');
const permit='Permit(address owner,address spender,uint256 value,uint256 nonce,uint256 deadline)';
const domain='EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)';
const hashes=new Map([[permit,'6e71edae12b1b97f4d1f60370fef10105fa2faae0126114a169c64845d6126c9'],
                      [domain,'8b73c3c69bb8fe3d512ecc4cf759cc79239f7b179b0ffacaa9a75d522b39400f']]);
function primitive(n) {
  return /^t_function_(ecrecover|keccak256|abiencodepacked|abiencode)_/.exec(n?.expression?.typeDescriptions?.typeIdentifier || '')?.[1];
}
function schema(m,n,text,seen=new Set()) {
  if (!n || seen.has(n.id)) return false;
  seen.add(n.id);
  if (primitive(n)==='keccak256' && n.arguments?.length===1)
    return n.arguments[0].nodeType==='Literal' && n.arguments[0].value===text;
  if (n.nodeType==='Literal' && n.kind==='number' && n.value)
    return n.value.toLowerCase()==='0x'+hashes.get(text);
  const d=m.declarations.get(n.referencedDeclaration);
  return !!(d && (d.constant || d.mutability==='immutable') && schema(m,d.value,text,seen));
}
function directHelper(m,host,n) {
  if (n?.nodeType!=='FunctionCall' || n.arguments.length || n.expression?.nodeType!=='Identifier') return;
  const decl=m.declarations.get(n.expression.referencedDeclaration);
  if (decl?.nodeType!=='FunctionDefinition') return;
  return decl.virtual ? m.method(host,signature(decl)) : decl;
}
function returned(fn) {
  const stmts=fn?.body?.statements;
  if (!fn?.modifiers?.length && stmts?.length===1 && stmts[0].nodeType==='Return') return stmts[0].expression;
}
function selection(fn) {
  const expr=returned(fn);
  if (expr?.nodeType==='Conditional') return expr;
  const body=fn?.body?.statements;
  if (fn?.modifiers?.length || body?.[0]?.nodeType!=='IfStatement') return;
  const branch=body[0];
  function arm(n) {
    const stmt=n?.nodeType==='Block' && n.statements.length===1 ? n.statements[0] : n;
    return stmt?.nodeType==='Return' && stmt.expression;
  }
  const yes=arm(branch.trueBody), no=arm(branch.falseBody || body[1]);
  if (yes && no && body.length===(branch.falseBody ? 1 : 2))
    return {condition:branch.condition,trueExpression:yes,falseExpression:no};
}
function signedTerm(m,n,child,term,host,sequence) {
  if (schema(m,n,permit)) return term('num',BigInt('0x'+hashes.get(permit)).toString());
  if (n.nodeType==='Literal' && n.hexValue==='1901' && ['string','hexString','unicodeString'].includes(n.kind))
    return term('typedPrefix');
  const fn=directHelper(m,host,n);
  if (fn && selection(fn) && hostDomains(m,host).includes(fn.id)) return term('domainMethod',fn.id);
  const op=primitive(n);
  if (!op) return 0;
  const args=n.arguments.map(a=>a.nodeType==='UnaryOperation' && a.operator==='++' && !a.prefix
    ? child(a.subExpression) : child(a));
  if (!args.length || !args.every(Boolean)) return 0;
  // A later recovery can read a different nonce, even at the same storage key.
  return op==='ecrecover' ? term(op,...args,sequence) : term(op,...args);
}
function chainBound(fn, assignment, arg) {
  if (arg?.memberName==='chainid' && arg.expression?.typeDescriptions?.typeIdentifier==='t_magic_block') return true;
  const statements=fn.body?.statements || [];
  const i=statements.findIndex(s=>s.expression?.id===assignment.id);
  const asm=statements[i-1];
  if (arg?.nodeType!=='Identifier' || asm?.nodeType!=='InlineAssembly' || asm.AST?.statements?.length!==1) return false;
  const op=asm.AST.statements[0];
  const refs=(asm.externalReferences || []).flatMap(r=>r.declaration!==undefined ? [r] : Object.values(r));
  return op.nodeType==='YulAssignment' && op.value?.functionName?.name==='chainid' &&
    op.variableNames.length===1 && refs.some(r=>r.src===op.variableNames[0].src && r.declaration===arg.referencedDeclaration);
}
function domainPreimage(m,fn,assignment,rhs) {
  const abi=rhs?.arguments?.[0], args=abi?.arguments, self=args?.[4];
  return primitive(rhs)==='keccak256' && primitive(abi)==='abiencode' && args.length===5 &&
    schema(m,args[0],domain) && chainBound(fn,assignment,args[3]) && self?.kind==='typeConversion' &&
    self.typeDescriptions?.typeString==='address' && self.arguments?.[0]?.name==='this' &&
    !m.declarations.has(self.arguments[0].referencedDeclaration);
}
function computeHostDomains(m,host) {
  const writes=new Map(), constructors=new Map(), methods=[];
  let opaque=false;
  for (const base of m.bases(host)) for (const f of base.nodes) {
    if (!f.body) continue;
    if (selection(f)) methods.push(f);
    const nodes=[...walk(f.body)];
    const constructor=(f.kind==='constructor' || f.isConstructor) &&
      !f.modifiers?.some(mod=>mod.kind!=='baseConstructorSpecifier') &&
      !nodes.some(n=>n.nodeType==='Return' || n.nodeType==='YulFunctionCall' &&
        ['return','stop','selfdestruct'].includes(n.functionName?.name));
    for (const n of nodes) {
      if (n.nodeType==='InlineAssembly' && (!n.AST || [...walk(n.AST)].some(x=>
          x.nodeType==='YulFunctionCall' && ['sstore','delegatecall','callcode'].includes(x.functionName?.name)))) opaque=true;
      if (['delegatecall','callcode'].includes(n.memberName)) opaque=true;
      if (n.nodeType!=='Assignment' && !(n.nodeType==='UnaryOperation' && ['delete','++','--'].includes(n.operator))) continue;
      const l=n.leftHandSide || n.subExpression;
      if (l?.nodeType==='TupleExpression') {
        for (const lhs of walk(l)) if (lhs.referencedDeclaration>0) {
          writes.set(lhs.referencedDeclaration,false);
          constructors.delete(lhs.referencedDeclaration);
        }
      }
      const id=l?.referencedDeclaration, decl=m.declarations.get(id);
      if (!decl?.stateVariable) continue;
      const ctor=constructor && n.operator==='=' &&
        f.body.statements.some(s=>s.expression===n);
      const unique=!writes.has(id);
      writes.set(id,unique && ctor && domainPreimage(m,f,n,n.rightHandSide));
      if (unique && ctor && decl.mutability==='immutable') constructors.set(id,n.rightHandSide);
      else constructors.delete(id);
    }
  }
  const ids=[...writes].filter(([id,valid])=>valid && (!opaque || constructors.has(id))).map(([id])=>id);
  for (const f of methods) {
    const cond=selection(f), test=cond.condition;
    if (test?.nodeType!=='BinaryOperation' || !['==','!='].includes(test.operator)) continue;
    const [cached,compute]=test.operator==='==' ? [cond.trueExpression,cond.falseExpression] : [cond.falseExpression,cond.trueExpression];
    const helper=directHelper(m,host,compute);
    if (!helper || cached.nodeType!=='Identifier' || directHelper(m,host,constructors.get(cached.referencedDeclaration))!==helper ||
        !domainPreimage(m,helper,compute,returned(helper))) continue;
    const chain=n=>n?.memberName==='chainid' && n.expression?.typeDescriptions?.typeIdentifier==='t_magic_block';
    if ([[test.leftExpression,test.rightExpression],[test.rightExpression,test.leftExpression]].some(([live,initial])=>
        chain(live) && initial.nodeType==='Identifier' && chain(constructors.get(initial.referencedDeclaration)))) ids.push(f.id);
  }
  return ids;
}
const domainsByHost=new WeakMap();
function hostDomains(m,host) {
  if (!domainsByHost.has(host)) domainsByHost.set(host,computeHostDomains(m,host));
  return domainsByHost.get(host);
}
module.exports={signedTerm,hostDomains};
