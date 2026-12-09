'use strict';

const {sha, walk} = require('../73-smt-path-feasibility/ast.cjs');
const type = node => node?.typeDescriptions?.typeString;
const params = method => method.params.map(type);
const returns = method => method.n.returnParameters.parameters.map(type);

function hasSignature(method, name, parameters, result) {
  return method?.fn && method.name === name && ['external', 'public'].includes(method.n.visibility)
    && params(method).join(',') === parameters && returns(method).join(',') === result;
}

// Check the receiver's declared interface, including inherited methods. Legacy
// tokens often use an abstract two-method interface with a project-specific name.
function tokenInterface(unit, receiver) {
  const match = /^t_contract.*\$(\d+)$/.exec(receiver?.typeDescriptions?.typeIdentifier || '');
  const contract = match && unit.ids.get(Number(match[1]));
  if (!contract?.line) return false;
  const methods = contract.line.flatMap(c => c.methods);
  return methods.some(m => hasSignature(m, 'balanceOf', 'address', 'uint256')) &&
    methods.some(m => hasSignature(m, 'transfer', 'address,uint256', 'bool'));
}

function argument(call, method, index, bound = false) {
  if (call.names?.length) return call.arguments[call.names.indexOf(method.params[index].name)];
  return call.arguments[index - Number(bound)];
}

// Only the reviewed forwarding path is pinned. Ignore formatting, comments
// and unrelated library methods. Follow solc's resolved declaration at each hop.
const openZeppelin = [
  ['safeTransfer', 'b372df92d2456f0b95244498087cc55dd0ace88dbc293b85437291593a2c9199'],
  ['_callOptionalReturn', '0ba41e348d17f318a036ebf491c75b085820a78678fb97d140fcd1b6fe9896b4'],
  ['functionCall', '479fd1dab8a69aee706f03afd3f188fda8f664ce05180927cf3e3ccfd9b17b2a'],
  ['functionCallWithValue', '3e75e8230a63a870eb2e4a21953af2e32afaf10cf601da52ab476e3f2f3df141'],
];
const reviewed = new WeakMap();
function knownForwarder(method) {
  if (reviewed.has(method)) return reviewed.get(method);
  let current = method;
  const matches = openZeppelin.every(([name, digest], index) => {
    if (current?.c?.n.contractKind !== 'library' || current.name !== name) return false;
    const tokens = current.u.text(current.n).match(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\/\/[^\r\n]*|\/\*[\s\S]*?\*\/|[\w$]+|>=|==|\|\||[^\s]/g);
    const code = tokens.filter(token => !token.startsWith('//') && !token.startsWith('/*'));
    if (sha(JSON.stringify(code)) !== digest) return false;
    const next = openZeppelin[index + 1];
    if (next) {
      const call = [...walk(current.n.body)].find(n => n.nodeType === 'FunctionCall' &&
        (n.expression.name || n.expression.memberName) === next[0]);
      current = current.u.ids.get(call?.expression.referencedDeclaration);
    }
    return true;
  });
  reviewed.set(method, matches);
  return matches;
}

// Also accept a library with a single, unmodified forwarding statement. Bind
// the token, recipient and amount by declaration ID, independent of local names.
function directForwarder(method) {
  if (method.n.modifiers?.length || method.n.body?.statements.length !== 1) return false;
  const statement = method.n.body.statements[0];
  if (!['ExpressionStatement', 'Return'].includes(statement.nodeType)) return false;
  let inner = statement.expression;
  if (inner?.expression?.typeDescriptions?.typeIdentifier?.startsWith('t_function_require_'))
    inner = inner.arguments[0];
  const head = inner?.expression;
  const target = method.u.ids.get(head?.referencedDeclaration);
  if (!head?.typeDescriptions?.typeIdentifier?.startsWith('t_function_external_') ||
      !hasSignature(target, 'transfer', 'address,uint256', 'bool')) return false;
  const operands = [head.expression, argument(inner, target, 0), argument(inner, target, 1)];
  return operands.every((n, i) => n?.nodeType === 'Identifier' && n.referencedDeclaration === method.params[i].id);
}

function paymentUses(call, unit) {
  if (call.nodeType !== 'FunctionCall' || call.expression?.nodeType !== 'MemberAccess') return [];
  const head = call.expression;
  const receiver = head.expression;
  const kind = head.typeDescriptions?.typeIdentifier || '';
  if (/^t_function_(?:send|transfer)_/.test(kind) && /^address(?: payable)?$/.test(type(receiver)))
    return [{node:receiver, kind:'native_payment_recipient'}];

  if (!['transfer', 'safeTransfer'].includes(head.memberName)) return [];
  const method = unit.ids.get(head.referencedDeclaration);
  if (head.memberName === 'transfer') {
    if (!kind.startsWith('t_function_external_') || !tokenInterface(unit, receiver) ||
        !hasSignature(method, 'transfer', 'address,uint256', 'bool')) return [];
    return [{node:receiver, kind:'settlement_asset'}, {node:argument(call, method, 0), kind:'token_payment_recipient'}];
  }

  if (method?.c?.n.contractKind !== 'library' || method.name !== 'safeTransfer' ||
      method.n.visibility !== 'internal' || method.params.length !== 3 ||
      params(method).slice(1).join(',') !== 'address,uint256') return [];
  const bound = call.arguments.length === 2;
  const token = bound ? receiver : argument(call, method, 0);
  if (!tokenInterface(unit, token) || !(knownForwarder(method) || directForwarder(method))) return [];
  return [{node:token, kind:'settlement_asset'}, {node:argument(call, method, 1, bound), kind:'token_payment_recipient'}];
}

module.exports = {paymentUses};
