'use strict';
const {type, formals, signature} = require('../rules/218-model.cjs');

// Resolve the ABI on the executing host, including compiler-generated getters.
function coordinate(m, host, name, depth) {
  const expected = name + '(' + Array(depth).fill('address').join(',') + ')';
  for (const base of m.bases(host)) {
    for (const d of base.nodes) {
      if (d.name !== name || !['public','external'].includes(d.visibility)) continue;
      if (d.stateVariable) {
        let t = d.typeName;
        for (let i=0; i<depth; ++i) {
          if (t?.nodeType !== 'Mapping' || type(t.keyType) !== 'address') return null;
          t = t.valueType;
        }
        return type(t) === 'uint256' ? d.id : null;
      }
      if (d.nodeType !== 'FunctionDefinition' || signature(d) !== expected) continue;
      const statements = d.body?.statements || [];
      if (d.modifiers?.length || statements.length !== 1 || statements[0].nodeType !== 'Return') return null;
      let value = statements[0].expression;
      if (type(value) !== 'uint256') return null;
      for (const parameter of [...formals(d)].reverse()) {
        if (value?.nodeType !== 'IndexAccess' || value.indexExpression?.nodeType !== 'Identifier' ||
            value.indexExpression.referencedDeclaration !== parameter.id) return null;
        value = value.baseExpression;
      }
      const field = m.declarations.get(value?.referencedDeclaration);
      return value?.nodeType === 'Identifier' && field?.stateVariable ? field.id : null;
    }
  }
  return null;
}
function tokenGetters(m, host) {
  return {supply:coordinate(m,host,'totalSupply',0), balance:coordinate(m,host,'balanceOf',1), allowance:coordinate(m,host,'allowance',2), domains:require('./signed_terms.cjs').hostDomains(m,host)};
}
module.exports = {tokenGetters};
