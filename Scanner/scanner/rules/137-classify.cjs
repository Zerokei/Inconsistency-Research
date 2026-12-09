'use strict';
function elementary(n) {
  return n?.nodeType === 'ElementaryTypeNameExpression'
    ? (typeof n.typeName === 'string' ? n.typeName : n.typeName?.name) : undefined;
}
function conversion(n) {
  if (n.nodeType !== 'FunctionCall') return null;
  const e = n.expression;
  return elementary(e) || (e?.name==='payable' ? 'payable' : null) ||
    (n.kind === 'typeConversion' ? (e.name || e.memberName || 'user-defined') : null);
}
function addressForm(n) {
  if (!['address','payable'].includes(conversion(n)) || n.arguments.length!==1) return null;
  const arg=n.arguments[0];
  if(arg.nodeType==='Literal' && arg.kind==='number' && /^(?:0+|0x0+)$/i.test(arg.value)) return 'address(0)';
  if(arg.nodeType==='Identifier' && arg.name==='this') return 'address(this)';
  return null;
}
function memberTag(n) {
  const base=n.expression?.name;
  return ['block','msg','tx'].includes(base) ? base+'.'+n.memberName : null;
}
function explain(n,expected,enc) {
  const actual=n.typeDescriptions?.typeString || '';
  switch(n.nodeType) {
    case 'FunctionCall': {
      const cast=conversion(n);
      if(cast) return ['conversion',addressForm(n) || cast+'(…)'];
      const e=n.expression, label=e.name || e.memberName || e.nodeType;
      return ['call',(e.nodeType==='MemberAccess'?'member:':'direct:')+label];
    }
    case 'IndexAccess': return ['index',n.baseExpression.typeDescriptions?.typeString?.startsWith('mapping(') ? 'mapping' :
      (/\[[0-9]*\]/.test(n.baseExpression.typeDescriptions?.typeString || '') ? 'array' : 'index_unspecified')];
    case 'MemberAccess': {
      const tag=memberTag(n);
      if(tag==='msg.sender') return ['type_binding','msg.sender expected '+expected];
      if(tag) return ['environment',tag];
      if(n.memberName==='length') return ['length','.length'];
      return ['member','.'+n.memberName];
    }
    case 'BinaryOperation': return ['operator',n.operator];
    case 'UnaryOperation': return ['operator','unary '+n.operator];
    case 'Identifier': {
      const d=enc.decl(n), own=enc.type(n);
      if(n.name==='now') return ['environment','now'];
      return ['type_binding',own && own!==expected ? own+' -> '+expected :
        (d ? ('unsupported '+(actual || d.typeName?.name || d.typeName?.nodeType || 'type')) : 'unbound identifier')];
    }
    case 'Literal': return ['type_binding','literal '+n.kind+(n.subdenomination?' with unit':'')];
    default: return ['other',n.nodeType];
  }
}
module.exports={explain,addressForm,memberTag};
