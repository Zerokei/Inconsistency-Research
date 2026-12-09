'use strict';
// Only compiler primitives and the encoded operation define a signed instruction.
const {walk}=require('../rules/73-ast.cjs');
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
function signedTerm(m,n,child,term) {
  if (schema(m,n,permit)) return term('num',BigInt('0x'+hashes.get(permit)).toString());
  if (n.nodeType==='Literal' && n.hexValue==='1901' && ['string','hexString','unicodeString'].includes(n.kind))
    return term('typedPrefix');
  const op=primitive(n);
  if (!op) return 0;
  const args=n.arguments.map(a=>a.nodeType==='UnaryOperation' && a.operator==='++' && !a.prefix
    ? child(a.subExpression) : child(a));
  if (!args.length || !args.every(Boolean)) return 0;
  return term(op,...args);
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
// A domain prepared at construction belongs to this host only when the typed preimage
// binds the verifying address. Reject ambiguous writers and domains supplied by calldata.
function hostDomains(m,host) {
  const writes=new Map();
  for (const base of m.bases(host)) for (const f of base.nodes) {
    if (!f.body) continue;
    for (const n of walk(f.body)) {
      if (n.nodeType==='InlineAssembly' && (!n.AST || [...walk(n.AST)].some(x=>
          x.nodeType==='YulFunctionCall' && ['sstore','delegatecall','callcode'].includes(x.functionName?.name)))) return [];
      if (['delegatecall','callcode'].includes(n.memberName)) return [];
      if (n.nodeType!=='Assignment' && n.nodeType!=='UnaryOperation') continue;
      const l=n.leftHandSide || n.subExpression;
      if (l?.nodeType==='TupleExpression') {
        for (const lhs of walk(l)) if (lhs.referencedDeclaration>0) writes.set(lhs.referencedDeclaration,false);
      }
      const id=l?.referencedDeclaration;
      if (!id || m.declarations.get(id)?.typeDescriptions?.typeString!=='bytes32') continue;
      const rhs=n.rightHandSide, abi=rhs?.arguments?.[0], args=abi?.arguments;
      const self=args?.[4];
      const bound=(f.kind==='constructor' || f.isConstructor) && n.operator==='=' &&
        primitive(rhs)==='keccak256' && primitive(abi)==='abiencode' && args.length===5 &&
        schema(m,args[0],domain) && chainBound(f,n,args[3]) && self?.kind==='typeConversion' && self.typeDescriptions?.typeString==='address' &&
        self.arguments?.[0]?.name==='this' && !m.declarations.has(self.arguments[0].referencedDeclaration);
      writes.set(id,(writes.get(id) ?? true) && !!bound);
    }
  }
  return [...writes].filter(([,valid])=>valid).map(([id])=>id);
}
module.exports={signedTerm,hostDomains};
