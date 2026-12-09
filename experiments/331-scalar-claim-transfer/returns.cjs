'use strict';
const {span,walk}=require('../../Scanner/scanner/rules/73-ast.cjs');
const {type,index}=require('../../Scanner/scanner/rules/218-model.cjs');

// A small typed language for scalar return values. External read symbols
// can only be supplied later by a frame actually observed at this callsite.
function summaries(ctx) {
  const model=index(ctx.units), result={};
  for (const unit of ctx.units) for (const fn of walk(unit.tree)) {
    if (fn.nodeType!=='FunctionDefinition' || !['pure','view'].includes(fn.stateMutability) ||
        fn.modifiers?.length || fn.body?.statements?.length!==1) continue;
    const statement=fn.body.statements[0];
    if (statement.nodeType!=='Return') continue;
    function expression(n) {
      if (!n) return null;
      const t=type(n);
      if (n.nodeType==='TupleExpression' && n.components?.length===1) return expression(n.components[0]);
      if (n.nodeType==='FunctionCall' && n.kind==='typeConversion' && /^uint\d+$/.test(t) &&
          n.arguments[0]?.kind==='number') return expression(n.arguments[0]);
      if (n.nodeType==='Literal' && n.kind==='number' && !n.subdenomination && /^[0-9]+$/.test(n.value))
        return ['literal',n.value];
      if (n.nodeType==='Identifier' && (/^uint\d+$/.test(t)||t==='address'||t.startsWith('contract '))) {
        const id=n.referencedDeclaration;
        const arg=fn.parameters.parameters.findIndex(p=>p.id===id);
        if (arg>=0) return ['argument',arg];
        if (model.declarations.get(id)?.stateVariable) return ['state',id];
      }
      if (n.nodeType==='FunctionCall' && n.kind==='functionCall' && /^uint\d+$/.test(t) &&
          ['view','pure'].includes(model.declarations.get(n.expression.referencedDeclaration)?.stateMutability))
        return ['read',...span(n)];
      let op,children;
      if (n.nodeType==='BinaryOperation' && !n.function && ['+','-','==','!=','<','<=','>','>='].includes(n.operator)) {
        op=n.operator; children=[n.leftExpression,n.rightExpression];
      } else if (n.nodeType==='Conditional') {
        op='ite'; children=[n.condition,n.trueExpression,n.falseExpression];
      } else return null;
      const args=children.map(expression);
      return args.every(v=>v!==null)?[op,...args]:null;
    }
    const body=expression(statement.expression);
    if (body) (result[unit.path] ||= []).push({span:span(fn),body});
  }
  return result;
}
module.exports={summaries};
