'use strict';

const {walk} = require('../../Scanner/scanner/rules/73-ast.cjs');
const {type, index, signature, formals, callSemantics} = require('../../Scanner/scanner/rules/218-model.cjs');
const {keccak256} = require('../../Scanner/node_modules/js-sha3');

// Lower pure legacy call-option setters to the same AST view as modern solc.
// Limit this projection to a built-in bare call. Preserve the original byte span.
function options(call) {
  const names = [], values = [];
  let head = call.expression;
  while (head.nodeType === 'FunctionCall' && head.arguments.length === 1) {
    const setter = head.expression;
    const kind = /^t_function_set(gas|value)_/.exec(setter.typeDescriptions?.typeIdentifier || '');
    if (!kind || names.includes(kind[1])) return;
    const arg = head.arguments[0];
    if (!['Literal', 'Identifier'].includes(arg.nodeType)) return;
    names.unshift(kind[1]);
    values.unshift(arg);
    head = setter.expression;
  }
  if (!names.length || !/^t_function_barecall_/.test(head.typeDescriptions?.typeIdentifier || '')) return;
  call.expression = {...call.expression, nodeType:'FunctionCallOptions', expression:head, names, options:values};
  delete call.expression.arguments;
}

// Index canonical scalar signatures. Retain only an unambiguous signature and
// agreement across all declarations on operand roles. A declaration supplies
// the wire shape; it does not identify the contract at the dispatch address.
function abiIndex(model, compiled) {
  const declarations = new Map();
  for (const file of Object.values(compiled)) for (const contract of Object.values(file)) {
    for (const [sig,hex] of Object.entries(contract.evm.methodIdentifiers)) {
      const key = '0x' + hex;
      if (!declarations.has(key)) declarations.set(key,new Set());
      declarations.get(key).add(sig);
    }
  }
  const bySelector = new Map();
  for (const fn of model.declarations.values()) {
    if (fn.nodeType !== 'FunctionDefinition' || !fn.name ||
        !['public','external'].includes(fn.visibility)) continue;
    const fields = formals(fn).map(type);
    if (!fields.every(t => /^(address|bool|string|bytes(?:[1-9]|[12][0-9]|3[0-2])?|u?int[0-9]+)$/.test(t))) continue;
    const sig = signature(fn);
    const key = '0x' + keccak256(sig).slice(0,8);
    if (declarations.get(key)?.size!==1 || !declarations.get(key).has(sig)) continue;
    if (!bySelector.has(key)) bySelector.set(key,[]);
    bySelector.get(key).push(fn);
  }
  return bySelector;
}

function encodedMethod(call, model, bySelector) {
  const head = call.expression;
  if (head.nodeType !== 'MemberAccess' || head.expression.typeDescriptions?.typeIdentifier !== 't_magic_abi' ||
      !['encodeWithSignature','encodeWithSelector'].includes(head.memberName) || !call.arguments.length) return;
  const first = call.arguments[0];
  const decl = model.declarations.get(first.referencedDeclaration);
  const constant = decl?.constant && type(decl) === 'bytes4' ? decl.value : first;
  const value = constant.kind === 'typeConversion' && type(constant) === 'bytes4' ? constant.arguments[0] : constant;
  let key;
  if (head.memberName === 'encodeWithSignature' && first.kind === 'string') {
    key = '0x' + keccak256(first.value).slice(0,8);
  } else if (head.memberName === 'encodeWithSelector' && value.nodeType === 'Literal' &&
             /^0x[0-9a-f]{8}$/i.test(value.value)) {
    key = value.value.toLowerCase();
  }
  const candidates = bySelector.get(key);
  if (!candidates?.length) return;
  const [method] = candidates;
  if (candidates.some(fn=>signature(fn)!==signature(method))) return;
  const fields = formals(method).map((_,i)=>({kind:'argument',text:String(i)}));
  const role = {kind:'role',text:'self'};
  const shapes = candidates.map(fn=>{
    const fact = callSemantics(fn,fields,{kind:'role',text:'asset'},role,model);
    if (!fact) return null;
    // This experiment uses only the role relation. It never infers runtime
    // token family or a target implementation from a wire signature.
    const {family,...roles} = fact;
    return JSON.stringify(roles);
  });
  if (!shapes[0] || new Set(shapes).size!==1) return;
  if ((head.memberName === 'encodeWithSignature' && signature(method) !== first.value) ||
      call.arguments.slice(1).map(type).join(',') !== formals(method).map(type).join(',')) return;
  head.memberName = 'encodeWithSelector';
  call.arguments[0] = {nodeType:'MemberAccess', memberName:'selector', src:first.src,
    expression:{nodeType:'Identifier', referencedDeclaration:method.id, name:method.name, src:first.src}};
  return method;
}

function normalize(ctx,compiled) {
  const model = index(ctx.units);
  const bySelector = abiIndex(model,compiled);
  const evidence = [];
  for (const u of ctx.units) {
    const calls = [...walk(u.tree)].filter(n => n.nodeType === 'FunctionCall');
    for (const call of calls) {
      const old = call.expression;
      options(call);
      if (call.expression !== old) evidence.push({kind:'call_options', file:u.path, src:call.src});
      const method = encodedMethod(call,model,bySelector);
      if (method)
        evidence.push({kind:'abi_payload',file:u.path,src:call.src,signature:signature(method)});
    }
  }
  return evidence;
}
module.exports = {normalize};
