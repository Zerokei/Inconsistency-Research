'use strict';

// Enrich the existing function IR using the same compiler invocation and its call frames.
const {walk, span} = require('../73-smt-path-feasibility/ast.cjs');
const {type, formals, outputs, index, callSemantics} = require('../218-function-semantics/model.cjs');
const PULL = 'transferFrom(address,address,uint256)';
const SELECTOR = '0x23b872dd';
const YUL_NAME = '[a-zA-Z_$][a-zA-Z0-9_$]*';
// Match only an unconditional first statement passing the entire bytes memory object.
const asmCall = new RegExp('^assembly\\s*\\{\\s*(?:let\\s+' + YUL_NAME + '\\s*:=\\s*)?' +
  '(?<call>call\\s*\\(\\s*gas(?:\\s*\\(\\s*\\))?\\s*,\\s*(?<token>' + YUL_NAME + ')\\s*,\\s*0\\s*,\\s*' +
  'add\\s*\\(\\s*(?<data>' + YUL_NAME + ')\\s*,\\s*(?:32|0x20)\\s*\\)\\s*,\\s*' +
  'mload\\s*\\(\\s*(?<length>' + YUL_NAME + ')\\s*\\)\\s*,\\s*(?:' + YUL_NAME + '|0)\\s*,\\s*(?:32|0x20|0)\\s*\\))', 'd');

function yulCall(node, model) {
  const raw = model.text(node);
  const clean = raw.replace(/\/\/[^\n]*|\/\*[\s\S]*?\*\//g, comment => comment.replace(/[^\n]/g, ' '));
  const m = asmCall.exec(clean);
  if (!m || m.groups.data !== m.groups.length) return null;
  const [start] = span(node);
  const file = node.src.split(':')[2];
  const loc = name => {
    const [lo, hi] = m.indices.groups[name];
    return [start + Buffer.byteLength(raw.slice(0, lo)), Buffer.byteLength(raw.slice(lo, hi)), file].join(':');
  };
  const refs = (node.externalReferences || []).flatMap(ref => ref.declaration !== undefined ? [ref] : Object.values(ref));
  const id = name => refs.find(r => r.src === loc(name) && !r.isSlot && !r.isOffset)?.declaration;
  if (!id('token') || !id('data') || id('data') !== id('length')) return null;
  return {token: id('token'), data: id('data'), evidence: model.evidence({src:loc('call')})};
}

function abiCall(node, method) {
  return node?.nodeType === 'FunctionCall' && node.expression?.memberName === method &&
    node.expression.expression?.typeDescriptions?.typeIdentifier === 't_magic_abi';
}

function constantSelector(expr, model, selector = SELECTOR, signature = PULL) {
  const decl = model.declarations.get(expr?.referencedDeclaration);
  const value = decl?.constant && type(decl) === 'bytes4' ? decl.value : expr;
  if (value?.nodeType === 'Literal' && value.value?.toLowerCase() === selector)
    return {evidence:model.evidence(decl?.constant ? decl : expr)};
  const hash = value?.arguments?.[0];
  if (value?.kind !== 'typeConversion' || type(value) !== 'bytes4' || hash?.expression?.name !== 'keccak256' ||
      model.declarations.has(hash.expression.referencedDeclaration) || hash.arguments?.length !== 1 ||
      hash.arguments[0].kind !== 'string' || hash.arguments[0].value !== signature) return null;
  return {evidence:model.evidence(decl?.constant ? decl : value)};
}

function encoding(call, model) {
  if (call?.arguments?.length !== 4) return null;
  const [first, ...fields] = call.arguments;
  if (fields.map(type).join(',') !== 'address,address,uint256') return null;
  if (abiCall(call, 'encodeWithSignature') && first.kind === 'string' && first.value === PULL)
    return {fields, selectorSource:model.evidence(first)};
  const fixed = abiCall(call, 'encodeWithSelector') && constantSelector(first, model);
  return fixed ? {fields, selectorSource:fixed.evidence} : null;
}

function erc20Evidence(token, encoder, dispatch, targetPosition, dataPosition, model) {
  const iface = model.contractType(token);
  if (iface) {
    const allowance = model.method(iface, 'allowance(address,address)');
    const balance = model.method(iface, 'balanceOf(address)');
    const uintGetter = fn => fn && outputs(fn).length === 1 && type(outputs(fn)[0]) === 'uint256';
    if (!uintGetter(allowance) || !uintGetter(balance) || model.method(iface, 'ownerOf(uint256)')) return null;
    return {basis:'typed_fungible_interface', evidence:model.evidence(allowance)};
  }
  // A raw address and the shared ERC-20 / ERC-721 selector alone are ambiguous.
  // Require a sibling fungible transfer encoder using the same dispatch convention.
  const owner = model.owners.get(encoder.id);
  if (owner?.contractKind !== 'library' || targetPosition < 0) return null;
  for (const fn of owner.nodes.filter(n => n.nodeType === 'FunctionDefinition' && n !== encoder && n.body)) {
    for (const invoke of walk(fn.body)) {
      if (!dispatch) {
        const asset = invoke.expression?.expression;
        if (invoke.nodeType !== 'FunctionCall' || invoke.expression.memberName !== 'call' ||
            invoke.arguments.length !== 1 || asset?.nodeType !== 'Identifier' ||
            type(asset) !== 'address' || formals(fn)[targetPosition]?.id !== asset.referencedDeclaration ||
            !stableFormal(fn, asset.referencedDeclaration, invoke, false)) continue;
        const payload = invoke.arguments[0];
        if (abiCall(payload, 'encodeWithSelector') && payload.arguments.length === 3 &&
            payload.arguments.slice(1).map(type).join(',') === 'address,uint256' &&
            constantSelector(payload.arguments[0], model, '0xa9059cbb', 'transfer(address,uint256)'))
          return {basis:'same_library_inline_fungible_transfer_abi', evidence:model.evidence(payload)};
        continue;
      }
      if (invoke.nodeType !== 'FunctionCall' || invoke.names?.length || invoke.expression.referencedDeclaration !== dispatch.id) continue;
      const asset = invoke.arguments[targetPosition];
      if (asset?.nodeType !== 'Identifier' || !formals(fn).some(p => p.id === asset.referencedDeclaration && type(p) === 'address')) continue;
      const payload = invoke.arguments[dataPosition];
      if (abiCall(payload, 'encodeWithSignature') && payload.arguments.length === 3 &&
          payload.arguments[0].kind === 'string' && payload.arguments[0].value === 'transfer(address,uint256)' &&
          payload.arguments.slice(1).map(type).join(',') === 'address,uint256')
        return {basis:'same_library_fungible_transfer_abi', evidence:model.evidence(payload)};
    }
  }
  return null;
}

function stableFormal(decl, id, site, bytes) {
  const refers = n => n?.nodeType === 'Identifier' && n.referencedDeclaration === id;
  if (!formals(decl).some(p => p.id === id) || decl.modifiers?.length) return false;
  const [at] = span(site);
  for (const n of walk(decl.body)) {
    if (['ForStatement','WhileStatement','DoWhileStatement'].includes(n.nodeType)) return false;
    if (span(n)[0] >= at) continue;
    if (n.nodeType === 'InlineAssembly' || (bytes && refers(n))) return false;
    if ((n.nodeType === 'Assignment' && [...walk(n.leftHandSide)].some(refers)) ||
        (n.nodeType === 'UnaryOperation' && ['delete','++','--'].includes(n.operator) && refers(n.subExpression))) return false;
  }
  return true;
}

function addEncodedPulls(ir, units) {
  const model = index(units);
  const frames = new Map(ir.frames.map(f => [f.id, f]));
  const indexed = new Map();
  for (const unit of units) for (const n of walk(unit.tree))
    if (['FunctionCall','InlineAssembly'].includes(n.nodeType)) indexed.set(n.nodeType + ':' + unit.sha + ':' + n.src.split(':').slice(0,2).join(':'), n);
  const nodeAt = (kind, ev) => ev && indexed.get([kind, ev.source_sha256, ev.start_byte, ev.end_byte - ev.start_byte].join(':'));
  const adjusted = new Map(), additions = [];
  function recover(frame, dataId, tokenId, site, evidence, path, conditions, old) {
    if (!['internal','library_internal'].includes(frame?.kind)) return;
    const parent = frames.get(frame.parent), decl = model.declarations.get(frame.declaration.id);
    const encoder = model.declarations.get(parent?.declaration?.id);
    const invocation = nodeAt('FunctionCall',frame.callsite);
    if (!encoder || invocation?.expression?.referencedDeclaration !== decl.id || invocation.names?.length ||
        invocation.arguments.length !== formals(decl).length || !stableFormal(decl,dataId,site,true) ||
        !stableFormal(decl,tokenId,site,false)) return;
    const dataIndex = formals(decl).findIndex(p => p.id === dataId && type(p) === 'bytes');
    const targetIndex = formals(decl).findIndex(p => p.id === tokenId);
    const payload = invocation.arguments[dataIndex], parsed = encoding(payload, model);
    if (!parsed || targetIndex < 0) return;
    const token = formals(decl)[targetIndex];
    if (invocation.arguments.some(arg => arg !== payload && arg.nodeType !== 'Identifier')) return;
    const category = erc20Evidence(token,encoder,decl,targetIndex,dataIndex,model);
    if (!category) return;
    const values = parsed.fields.map(n => n.nodeType === 'Identifier' && stableFormal(encoder,n.referencedDeclaration,invocation,false)
      && parent.bindings.find(b => b.declaration_id === n.referencedDeclaration)?.value);
    if (values.some(v => !v || v.origin_precision === 'conservative' || v.display_truncated)) return;
    const asset = frame.bindings.find(b => b.declaration_id === tokenId)?.value;
    if (!asset || asset.origin_precision === 'conservative') return;
    const fields = callSemantics(null, values, asset, frame.execution_address, model,
      {name:'transferFrom', types:['address','address','uint256'], family:'erc20'});
    const proof = {selector:SELECTOR, encoding_evidence:model.evidence(payload), selector_evidence:parsed.selectorSource,
      token_family_basis:category.basis, token_family_evidence:category.evidence,
      encoding_frame:parent.id, dispatch_frame:frame.id, calldata_layout_verified:true};
    const base = old || {id:'effect:' + (ir.effects.length + additions.length + 1), frame:frame.id, path,
      conditions, outcome:'attempt', implementation_scope:frame.dispatch === 'conditional_compiled_body'
        ? 'conditional_compiled_body' : 'entry_execution_scope'};
    const next = {...base,...fields,...proof,evidence,confidence:'source_bound_encoded_payment_intent'};
    if (old) adjusted.set(old.id,next);
    else additions.push(next);
  }
  for (const e of ir.effects) {
    if (e.kind !== 'low_level_call' || e.method !== 'call') continue;
    const f = frames.get(e.frame), site = nodeAt('FunctionCall',e.evidence);
    if (f?.kind !== 'low_level' || site?.expression?.memberName !== 'call' || site.arguments.length !== 1) continue;
    const [data] = site.arguments, target = site.expression.expression;
    if (abiCall(data, 'encodeWithSelector')) {
      const parsed = encoding(data, model);
      const frame = frames.get(f.parent);
      const decl = model.declarations.get(frame?.declaration?.id);
      if (!parsed || !decl || !e.target || e.target.origin_precision === 'conservative' ||
          e.target.display_truncated) continue;
      const token = target.kind === 'typeConversion' && type(target) === 'address' ? target.arguments[0] : target;
      if (token?.nodeType !== 'Identifier' || !stableFormal(decl, token.referencedDeclaration, site, false)) continue;
      const position = formals(decl).findIndex(p => p.id === token.referencedDeclaration);
      const category = erc20Evidence(token, decl, null, position, null, model);
      if (!category) continue;
      const values = parsed.fields.map(n => n.nodeType === 'Identifier' &&
        stableFormal(decl, n.referencedDeclaration, site, false) &&
        frame.bindings.find(b => b.declaration_id === n.referencedDeclaration)?.value);
      if (values.some(v => !v || v.origin_precision === 'conservative' || v.display_truncated)) continue;
      const fields = callSemantics(null, values, e.target, f.sender, model,
        {name:'transferFrom', types:['address','address','uint256'], family:'erc20'});
      adjusted.set(e.id, {...e, ...fields, selector:SELECTOR, encoding_evidence:model.evidence(data),
        selector_evidence:parsed.selectorSource, token_family_basis:category.basis, token_family_evidence:category.evidence,
        encoding_frame:frame.id, dispatch_frame:f.id, calldata_layout_verified:true,
        confidence:'source_bound_encoded_payment_intent'});
    } else if (data.nodeType === 'Identifier' && target.nodeType === 'Identifier')
      recover(frames.get(f.parent),data.referencedDeclaration,target.referencedDeclaration,site,e.evidence,e.path,e.conditions,e);
  }
  for (const u of ir.unresolved) {
    if (u.reason !== 'inline_assembly_not_fully_modeled') continue;
    const site = nodeAt('InlineAssembly',u.evidence);
    const sink = site && yulCall(site,model);
    if (!sink || ir.effects.some(e => e.confidence === 'source_bound_encoded_payment_intent' &&
        e.frame === u.frame && e.evidence.start_byte === sink.evidence.start_byte &&
        e.evidence.source_sha256 === sink.evidence.source_sha256 &&
        JSON.stringify(e.conditions) === JSON.stringify(u.conditions))) continue;
    recover(frames.get(u.frame),sink.data,sink.token,site,sink.evidence,u.path,u.conditions,null);
  }
  return {...ir, effects:[...ir.effects.map(e => adjusted.get(e.id) || e), ...additions]};
}
module.exports = {addEncodedPulls};
