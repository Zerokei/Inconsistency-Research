'use strict';

// Experiment 191's first-modifier proof, with declaration lookup in the joint AST.
// A later onlyOwner modifier is deliberately left to the downstream stages.
function ownerProof(entry, chain, byId) {
  function resolve(expr, kind) {
    const def = byId.get(expr?.referencedDeclaration);
    if (def?.nodeType !== kind || def.parameters?.parameters.length !== 0) return;
    if (def.visibility === 'private') return def;
    return chain.flatMap(c => c.nodes).find(n =>
      n.nodeType === kind && n.name === def.name && n.parameters?.parameters.length === 0);
  }
  function getter(n, depth = 0) {
    if (!n || depth > 4) return;
    if (n.nodeType === 'MemberAccess' && n.expression?.name === 'msg' && n.memberName === 'sender') return 'caller';
    const v = byId.get(n.referencedDeclaration);
    if (v?.stateVariable && ['owner', '_owner', '_OWNER_'].includes(v.name) &&
        /^address/.test(v.typeDescriptions.typeString)) return 'owner';
    if (n.nodeType !== 'FunctionCall' || n.arguments.length) return;
    const f = resolve(n.expression, 'FunctionDefinition');
    if (f?.modifiers?.length || f?.body?.statements.length !== 1) return;
    const s = f.body.statements[0];
    if (s.nodeType === 'Return') return getter(s.expression, depth + 1);
  }
  function compare(n, op) {
    return n?.operator === op &&
      [getter(n.leftExpression), getter(n.rightExpression)].sort().join(',') === 'caller,owner';
  }
  function check(s, depth = 0) {
    if (!s || depth > 3) return false;
    if (s.nodeType === 'IfStatement' && !s.falseBody) {
      const body = s.trueBody;
      const act = body.nodeType === 'Block' && body.statements.length === 1 ? body.statements[0] : body;
      return act.nodeType === 'RevertStatement' && compare(s.condition, '!=');
    }
    const x = s.expression;
    if (x?.nodeType !== 'FunctionCall') return false;
    if (x.expression.name === 'require' && x.expression.typeDescriptions?.typeIdentifier?.startsWith('t_function_require'))
      return compare(x.arguments[0], '==');
    const f = resolve(x.expression, 'FunctionDefinition');
    return !x.arguments.length && !f?.modifiers?.length && f?.body?.statements.length === 1 &&
      check(f.body.statements[0], depth + 1);
  }
  const modifier = resolve(entry.modifiers[0]?.modifierName, 'ModifierDefinition');
  const body = modifier?.body?.statements;
  if (body?.length === 2 && body[1].nodeType === 'PlaceholderStatement' && check(body[0])) return modifier;
}
module.exports = {ownerProof};
