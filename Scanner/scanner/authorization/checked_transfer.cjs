'use strict';
// Validate the executed library body and the positional ABI. Only these memory layouts
// and this all-or-revert return convention have a summary.
const {type} = require('../rules/218-model.cjs');

function verifiedTransfer(fn) {
  const params = fn?.parameters?.parameters || [];
  const pull = params.length === 4;
  const types = params.map(type).join(',');
  if (types !== (pull ? 'address,address,address,uint256' : 'address,address,uint256') ||
      fn.visibility !== 'internal' || fn.modifiers.length || fn.returnParameters.parameters.length ||
      fn.body?.statements.length !== 1) return;
  const asm = fn.body.statements[0];
  if (asm.nodeType !== 'InlineAssembly' || !asm.AST) return;
  const names = new Map();
  for (const r of asm.externalReferences || []) {
    const i = params.findIndex(p => p.id === r.declaration);
    if (i < 0 || r.isSlot || r.isOffset) return;
    names.set(r.src, ['asset', ...(pull ? ['payer'] : []), 'to', 'amount'][i]);
  }
  let local;
  function expression(n) {
    if (n?.nodeType === 'YulLiteral' && n.kind === 'number') return BigInt(n.value).toString(16);
    if (n?.nodeType === 'YulIdentifier') return names.get(n.src) || (n.name === local ? 'saved' : '?');
    if (n?.nodeType === 'YulFunctionCall')
      return n.functionName.name + '(' + n.arguments.map(expression).join(',') + ')';
    return '?';
  }
  const actual = [];
  for (const s of asm.AST.statements) {
    if (s.nodeType === 'YulVariableDeclaration' && s.variables.length === 1 && !local) {
      local = s.variables[0].name;
      actual.push('let ' + expression(s.value));
    } else if (s.nodeType === 'YulExpressionStatement') {
      actual.push(expression(s.expression));
    } else if (s.nodeType === 'YulIf') {
      // The failure block must unconditionally revert without any other effects.
      const fail = s.body.statements.map(x => expression(x.expression));
      if (fail.length !== 2 || !/^mstore\(0,[0-9a-f]+\)$/.test(fail[0]) || fail[1] !== 'revert(1c,4)') return;
      actual.push('reject ' + expression(s.condition));
    } else return;
  }
  const prefix = pull ? ['let mload(40)', 'mstore(60,amount)', 'mstore(40,to)', 'mstore(2c,shl(60,payer))',
    'mstore(c,23b872dd000000000000000000000000)'] :
    ['mstore(14,to)', 'mstore(34,amount)', 'mstore(0,a9059cbb000000000000000000000000)'];
  const layout = pull ? '1c,64' : '10,44';
  const result = 'reject iszero(and(or(eq(mload(0),1),iszero(returndatasize())),call(gas(),asset,0,'+layout+',0,20)))';
  const suffix = pull ? ['mstore(60,0)', 'mstore(40,saved)'] : ['mstore(34,0)'];
  if (actual.join(';') === [...prefix, result, ...suffix].join(';')) return pull ? 'pull' : 'push';
}
module.exports = {verifiedTransfer};

// A one-block arithmetic helper. External identifiers bind to solc declarations.
function assemblyResult(fn) {
  const block = fn?.body?.statements;
  if (block?.length !== 1 || fn.modifiers.length || fn.returnParameters.parameters.length !== 1) return;
  const asm = block[0], refs = new Map();
  if (asm.nodeType !== 'InlineAssembly' || !asm.AST) return;
  const params = fn.parameters.parameters;
  const out = fn.returnParameters.parameters[0];
  for (const r of asm.externalReferences || []) {
    const index = params.findIndex(p => p.id === r.declaration);
    if (r.isSlot || r.isOffset || (index < 0 && r.declaration !== out.id)) return;
    refs.set(r.src, index < 0 ? 'result' : 'p'+index);
  }
  function expr(n) {
    if (n?.nodeType === 'YulLiteral' && n.kind === 'number') return BigInt(n.value).toString(16);
    if (n?.nodeType === 'YulIdentifier') return refs.get(n.src);
    if (n?.nodeType === 'YulFunctionCall') return n.functionName.name+'('+n.arguments.map(expr).join(',')+')';
  }
  const rows=asm.AST.statements, last=rows.at(-1);
  if (type(out)!=='uint256' || last?.nodeType!=='YulAssignment' || last.variableNames.length!==1 ||
      refs.get(last.variableNames[0].src)!=='result') return;
  const value=expr(last.value);
  if (params.map(type).join(',')==='address,address' && rows.length===3 &&
      expr(rows[0].expression)==='mstore(14,p1)' && expr(rows[1].expression)==='mstore(0,70a08231000000000000000000000000)' &&
      value==='mul(mload(20),and(gt(returndatasize(),1f),staticcall(gas(),p0,10,24,20,20)))') return 'balance';
  if (params.map(type).join(',')!=='uint256,uint256,uint256' || rows.length!==2 || rows[0].nodeType!=='YulIf' ||
      expr(rows[0].condition)!=='iszero(mul(p2,iszero(mul(p1,gt(p0,div(not(0),p1))))))' ||
      rows[0].body.statements.length!==2 || !/^mstore\(0,[0-9a-f]+\)$/.test(expr(rows[0].body.statements[0].expression)) ||
      expr(rows[0].body.statements[1].expression)!=='revert(1c,4)') return;
  if (value==='div(mul(p0,p1),p2)') return 'floor';
  if (value==='add(iszero(iszero(mod(mul(p0,p1),p2))),div(mul(p0,p1),p2))') return 'ceil';
}
module.exports.assemblyResult = assemblyResult;
