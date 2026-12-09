'use strict';
const {walk, callable} = require('../73-smt-path-feasibility/ast.cjs');

function zeroAddress(expr) {
  return expr?.nodeType === 'FunctionCall' && expr.kind === 'typeConversion' &&
    expr.typeDescriptions?.typeString === 'address' && expr.arguments.length === 1 &&
    expr.arguments[0].nodeType === 'Literal' && expr.arguments[0].value === '0';
}

// A shared token-update helper may debit and credit on ordinary transfers. Use
// a zero-origin internal call only when its resolved body also contains the
// matching supply increase, balance write and Transfer event.
function zeroSourceIssuance(call, target, ledgers, text) {
  const params = target.parameters.parameters;
  if (!call.arguments.some(zeroAddress) || call.arguments.length !== params.length) return;
  const body = [...walk(target.body)];
  for (const node of body) {
    if (node.nodeType !== 'EmitStatement') continue;
    const event = node.eventCall;
    if (callable(event).name !== 'Transfer' || event.arguments.length !== 3) continue;
    const positions = event.arguments.map(arg => params.findIndex(p => p.id === arg.referencedDeclaration));
    if (positions.includes(-1) || new Set(positions).size !== 3) continue;
    const [origin, receiver, quantity] = positions;
    if (!zeroAddress(call.arguments[origin])) continue;
    const addsAmount = n => n.nodeType === 'Assignment' && n.operator === '+=' &&
      n.rightHandSide.referencedDeclaration === params[quantity].id;
    const creditsBalance = body.some(n => addsAmount(n) &&
      ledgers.get(n.leftHandSide.baseExpression?.referencedDeclaration) === 'balance' &&
      n.leftHandSide.indexExpression?.referencedDeclaration === params[receiver].id);
    const supplyInMintArm = body.some(n => {
      if (n.nodeType !== 'IfStatement' || n.condition.operator !== '==') return false;
      const operands = [n.condition.leftExpression, n.condition.rightExpression];
      return operands.some(x => x.referencedDeclaration === params[origin].id) && operands.some(zeroAddress) &&
        [...walk(n.trueBody)].some(w => addsAmount(w) && w.leftHandSide.nodeType === 'Identifier' &&
          /^_?totalSupply$/i.test(w.leftHandSide.name));
    });
    if (creditsBalance && supplyInMintArm) {
      return {kind:'issuance_event_with_storage_write', beneficiary:text(call.arguments[receiver]),
        token_or_amount:text(call.arguments[quantity]), origin:text(call.arguments[origin])};
    }
  }
}

// A spent aggregate may have an accrual function documenting the party its
// balance belongs to. Follow compiler-bound writes to the same scalar, then
// literal identifier references in that function's original documentation.
function policyNodes(entry, bases, declarations) {
  const assigned = (f, op) => [...walk(f.body)].filter(n => n.nodeType === 'Assignment' &&
    n.operator === op && declarations.get(n.leftHandSide.referencedDeclaration)?.stateVariable);
  const spent = new Set(assigned(entry, '-=').map(a => a.leftHandSide.referencedDeclaration));
  if (!spent.size) return [];
  const members = bases.flatMap(c => c.nodes);
  const funcs = members.filter(n => n.nodeType === 'FunctionDefinition' && n.body);
  const addresses = members.filter(n => n.stateVariable && /^address( payable)?$/.test(n.typeDescriptions?.typeString));
  const result = new Set();
  const recipients = new Set();
  for (const f of funcs) {
    if (!assigned(f, '+=').some(a => spent.has(a.leftHandSide.referencedDeclaration))) continue;
    const doc = typeof f.documentation === 'string' ? f.documentation : f.documentation?.text || '';
    const mentioned = new Set(doc.match(/[A-Za-z_$][A-Za-z0-9_$]*/g) || []);
    for (const slot of addresses) {
      if (!mentioned.has(slot.name)) continue;
      result.add(f);
      result.add(slot);
      recipients.add(slot.id);
    }
  }
  if (!recipients.size) return [];
  const writers = new Set();
  for (const f of funcs) {
    if (assigned(f, '=').some(a => recipients.has(a.leftHandSide.referencedDeclaration))) {
      result.add(f);
      writers.add(f.id);
    }
  }
  for (const f of funcs) {
    if (!['public', 'external'].includes(f.visibility) || f.kind === 'constructor') continue;
    if ([...walk(f.body)].some(n => n.nodeType === 'FunctionCall' && writers.has(callable(n).referencedDeclaration))) {
      result.add(f);
    }
  }
  return [...result];
}

module.exports = {policyNodes, zeroSourceIssuance};
