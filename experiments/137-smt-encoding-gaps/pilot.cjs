'use strict';
const {Encoding}=require('../135-always-passing-auth/proof.cjs');
const {addressForm,memberTag}=require('./classify.cjs');
const envTypes={'block.timestamp':'u256','block.number':'u256','block.chainid':'u256','msg.value':'u256','tx.origin':'u160'};
function scalar(t) {
  if (t==='bool') return 'Bool';
  if (/^address(?: payable)?$/.test(t)) return 'u160';
  const m=/^(u?int)(\d*)$/.exec(t || '');
  return m ? (m[1]==='int'?'i':'u')+(m[2]||256) : null;
}
function integerBound(n, expected) {
  if (n.nodeType !== 'MemberAccess' || !['min','max'].includes(n.memberName)) return null;
  const call = n.expression;
  if (call?.nodeType !== 'FunctionCall' || call.expression?.name !== 'type' || call.arguments.length !== 1) return null;
  const arg = call.arguments[0];
  if (arg.nodeType !== 'ElementaryTypeNameExpression') return null;
  const name = typeof arg.typeName === 'string' ? arg.typeName : arg.typeName?.name;
  const source = scalar(name);
  if (!/^[ui][0-9]+$/.test(source) || !/^[ui][0-9]+$/.test(expected)) return null;
  // Restrict to compiler-typed constants. Preserve the chosen comparison sort
  // and extend only a value representable at that width.
  if (scalar(n.typeDescriptions?.typeString) !== source) return null;
  const width = BigInt(source.slice(1));
  const signed = source[0] === 'i';
  const limit = 1n << (signed ? width-1n : width);
  const value = n.memberName === 'max' ? limit-1n : (signed ? -limit : 0n);
  const bits = Number(expected.slice(1));
  if ((expected[0] === 'i' ? BigInt.asIntN(bits,value) : BigInt.asUintN(bits,value)) !== value) return null;
  return '(_ bv'+BigInt.asUintN(bits,value)+' '+bits+')';
}
// Only reports complete translation, never asserts field aliases or new proofs.
// Each indexed/length observation gets a fresh scalar (over-approximation).
class Pilot extends Encoding {
  constructor(decl,features){super(decl);this.features=features;}
  extra(n){
    if(this.features.has('address') && addressForm(n)) return 'u160';
    if(this.features.has('environment') && n.nodeType==='MemberAccess') return envTypes[memberTag(n)];
    return null;
  }
  type(n){
    const base=super.type(n);
    if(base) return base;
    if(this.features.has('address') && n.nodeType==='MemberAccess' && memberTag(n)==='msg.sender') return 'u160';
    return this.extra(n);
  }
  term(n,expected){
    if (!n) return null;
    if (this.features.has('bounds')) {
      const bound=integerBound(n,expected);
      if (bound) return bound;
    }
    const extra=this.extra(n);
    if(extra && extra===expected) {
      if(addressForm(n)==='address(0)') return '(_ bv0 160)';
      return this.atom('ctx:'+(addressForm(n) || memberTag(n)),extra);
    }
    if(this.features.has('read') && n.nodeType==='MemberAccess' && n.memberName==='length' &&
      expected==='u256' && n.expression.nodeType==='Identifier' &&
      /(?:\[[0-9]*\]|^bytes(?:\s|$))/.test(n.expression.typeDescriptions?.typeString || ''))
      return this.atom('length:'+n.id,expected);
    if(this.features.has('read') && n.nodeType==='IndexAccess' && n.baseExpression.nodeType==='Identifier' &&
      n.indexExpression && this.type(n)===expected){
      const base=this.decl(n.baseExpression)?.typeName;
      const key=base?.nodeType==='Mapping' ? scalar(base.keyType?.name) :
        (base?.nodeType==='ArrayTypeName' ? 'u256' : null);
      if(key && this.term(n.indexExpression,key)) return this.atom('read:'+n.id,expected);
    }
    return super.term(n,expected);
  }
}
const configurations = {address:['address'],environment:['environment'],read:['read'],
  address_environment:['address','environment'],address_read:['address','read'],
  environment_read:['environment','read'],combined:['address','environment','read'],
  bounds:['bounds'],all_four:['address','environment','read','bounds']};
module.exports={Pilot,configurations};
