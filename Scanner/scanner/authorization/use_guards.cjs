'use strict';

// Only comparisons forced by the selected branch describe successful exercise.
function clockTerm(node) {
  if (node?.kind === 'typeConversion' && node.arguments.length === 1) {
    const type = node.typeDescriptions?.typeString;
    const inner = clockTerm(node.arguments[0]);
    if (inner && /^uint\d+$/.test(type)) return type === 'uint256' ? inner : type+'('+inner+')';
  }
  if (node?.nodeType === 'MemberAccess' && node.expression?.typeDescriptions?.typeIdentifier === 't_magic_block'
      && ['timestamp','number'].includes(node.memberName)) return 'block.'+node.memberName;
}

function guardUses(node, holds, frame) {
  const comparisons = [];
  function visit(n, positive) {
    if (n?.nodeType === 'UnaryOperation' && n.operator === '!') return visit(n.subExpression,!positive);
    if (n?.nodeType !== 'BinaryOperation' || n.function) return;
    const op = n.operator;
    if ((positive && op === '&&') || (!positive && op === '||')) {
      visit(n.leftExpression,positive);
      visit(n.rightExpression,positive);
      return;
    }
    if (!['<','<=','>','>='].includes(op)) return;
    const lowerFirst = (op === '<' || op === '<=') === positive;
    const [lo,hi] = lowerFirst ? [n.leftExpression,n.rightExpression] : [n.rightExpression,n.leftExpression];
    const lower=frame.lastRefs?.get(lo.id) || 0, upper=frame.lastRefs?.get(hi.id) || 0;
    if (lower || upper) comparisons.push({lower,upper,clockUpper:clockTerm(hi)});
  }
  visit(node,holds);
  return comparisons;
}

module.exports={guardUses};
