'use strict';
const {walk, span} = require('../73-smt-path-feasibility/ast.cjs');

const type = (node) => (node?.typeDescriptions?.typeString || '')
  .replace(/ (memory|storage|calldata)( ref| pointer)?/g, '').replace(/^address payable$/, 'address');
const formals = (node) => node?.parameters?.parameters || [];
const outputs = (node) => node?.returnParameters?.parameters || [];
const signature = (node) => node.nodeType === 'VariableDeclaration'
  ? node.name : node.name + '(' + formals(node).map(type).join(',') + ')';
const children = (node) => Object.values(node || {}).flat().filter((child) => child?.nodeType);
const unique = (values) => [...new Set(values)];
const MAX_EXPRESSION_LENGTH = 450;

function index(units) {
  const declarations = new Map(), owners = new Map(), locations = new Map(), contracts = [];
  for (const unit of units) {
    if (!['typed', 'pinned_typed'].includes(unit.mode)) throw Error('Typed compiler AST required');
    const fileIndex = unit.tree.src.split(':')[2];
    if (locations.has(fileIndex)) throw Error('Source units must share one compiler invocation');
    locations.set(fileIndex, unit);
    for (const node of walk(unit.tree)) {
      if (!Number.isInteger(node.id)) continue;
      if (declarations.has(node.id)) throw Error('Source units must share one compiler declaration index');
      declarations.set(node.id, node);
    }
    for (const node of unit.tree.nodes.filter((node) => node.nodeType === 'ContractDefinition')) {
      contracts.push(node);
      for (const member of node.nodes) owners.set(member.id, node);
    }
  }
  const source = (node) => locations.get(node?.src?.split(':')[2]);
  const text = (node) => source(node)?.text(node) || '';
  function evidence(node) {
    const unit = source(node);
    if (!unit) return null;
    const [start, end] = span(node);
    if (start < 0 || end <= start) return null;
    return {source_sha256: unit.sha, start_byte: start, end_byte: end,
      start_line: unit.lineAt(node), end_line: unit.lineAt({src: Math.max(start, end - 1) + ':1'}),
      text: unit.text(node)};
  }
  const contractType = (node) => {
    const name = /^contract (\S+)$/.exec(type(node))?.[1];
    if (!name) return null;
    const id = /\$(\d+)(?:_|$)/.exec(node.typeDescriptions.typeIdentifier || '')?.[1];
    const candidate = declarations.get(Number(id));
    if (candidate?.nodeType === 'ContractDefinition' && candidate.name === name) return candidate;
    const matches = contracts.filter((contract) => contract.name === name);
    return matches.length === 1 ? matches[0] : null;
  };
  const bases = (host) => (host?.linearizedBaseContracts || [host?.id])
    .map((id) => declarations.get(id)).filter(Boolean);
  function method(host, sig) {
    for (const contract of bases(host)) {
      const found = contract.nodes.find((node) => node.nodeType === 'FunctionDefinition' &&
        node.visibility !== 'private' && signature(node) === sig);
      if (found) return found;
    }
    return null;
  }
  const nameRoles = new Map([
    ['balanceof', ['balance', 1]], ['balances', ['balance', 1]],
    ['accounttokens', ['balance', 1]], ['allowance', ['allowance', 2]],
    ['allowances', ['allowance', 2]], ['transferallowances', ['allowance', 2]],
    ['totalsupply', ['supply', 0]],
  ]);
  const ledgers = new Map();
  for (const contract of contracts) {
    for (const node of contract.nodes) {
      if (node.nodeType !== 'VariableDeclaration' || !node.stateVariable) continue;
      const role = nameRoles.get(node.name.replace(/^_+/, '').toLowerCase());
      if (!role) continue;
      let datatype = node.typeName, mappings = 0;
      while (datatype?.nodeType === 'Mapping' && type(datatype.keyType) === 'address') {
        mappings++;
        datatype = datatype.valueType;
      }
      if (mappings === role[1] && /^uint\d*$/.test(type(datatype)))
        ledgers.set(node.id, {role: role[0], basis: 'storage_name_and_type', evidence: evidence(node)});
    }
    for (const node of contract.nodes) {
      if (node.nodeType !== 'FunctionDefinition' || !['balanceOf', 'allowance', 'totalSupply'].includes(node.name)) continue;
      const returns = node.body?.statements?.filter((row) => row.nodeType === 'Return') || [];
      if (node.body?.statements?.length !== 1 || returns.length !== 1) continue;
      const expected = {balanceOf: ['balance', 1], allowance: ['allowance', 2], totalSupply: ['supply', 0]}[node.name];
      let target = returns[0].expression;
      const keys = [];
      while (target?.nodeType === 'IndexAccess') {
        keys.unshift(target.indexExpression?.referencedDeclaration);
        target = target.baseExpression;
      }
      if (keys.length !== expected[1] || keys.some((id, position) => formals(node)[position]?.id !== id)) continue;
      const state = declarations.get(target?.referencedDeclaration);
      if (state?.stateVariable && /^uint\d*$/.test(type(returns[0].expression))) {
        ledgers.set(state.id, {role: expected[0], basis: 'direct_typed_getter', evidence: evidence(returns[0])});
      }
    }
  }
  return {declarations, owners, contracts, source, text, evidence, contractType, bases, method, ledgers};
}

function expression(kind, text, inputs = [], extra = {}) {
  const origins = unique(inputs.flatMap((input) => input?.origins || []));
  const result = {kind, text, origins, ...extra};
  if (kind.startsWith('unmodeled_') || inputs.some((input) => input?.origin_precision === 'conservative'))
    result.origin_precision = 'conservative';
  if (text.length > MAX_EXPRESSION_LENGTH) {
    result.text = text.slice(0, MAX_EXPRESSION_LENGTH - 1) + '…';
    result.display_truncated = true;
  }
  return result;
}
const reduceValue = (value) => {
  if (!value) return null;
  const {parts, fields, abi, alternatives, arithmetic, storagePath, ...view} = value;
  if (alternatives) view.alternatives = alternatives.map(({conditions, value: branch}) => ({
    conditions, value: {kind: branch.kind, text: branch.text, origins: branch.origins,
      origin_precision: branch.origin_precision},
  }));
  return view;
};
const valKey = (value) => JSON.stringify([value?.kind, value?.text, value?.origins]);
const addr = (value) => /^address(?: payable)?$/.test(value);
const uint = (value) => /^uint\d+$/.test(value);
function family(declaration, index) {
  const owner = index.owners.get(declaration?.id);
  const signatures = new Set(index.bases(owner).flatMap((contract) => contract.nodes
    .filter((node) => node.nodeType === 'FunctionDefinition').map(signature)));
  if (signatures.has('ownerOf(uint256)') && signatures.has('getApproved(uint256)')) return 'erc721';
  if (signatures.has('balanceOfBatch(address[],uint256[])') && signatures.has('isApprovedForAll(address,address)')) return 'erc1155';
  if (signatures.has('allowance(address,address)') && signatures.has('balanceOf(address)')) return 'erc20';
  return null;
}

function callSemantics(declaration, args, receiver, caller, model, fixed = {}) {
  if (!declaration && !fixed.name) return null;
  const name = fixed.name || declaration.name;
  const types = fixed.types || formals(declaration).map(type);
  const tokenFamily = fixed.family || family(declaration, model);
  const pick = (keys) => Object.fromEntries(keys.map((key, i) => [key, reduceValue(args[i])]));
  const token = reduceValue(receiver), operator = reduceValue(caller);
  const set = (kind, fields) => ({kind, ...fields});
  const eq = (...shape) => shape.length === types.length && shape.every((test, i) => test(types[i]));
  if (name === 'approve' && eq(addr, uint)) {
    if (tokenFamily === 'erc721') return set('token_approval_intent', {asset: token, operator,
      ...pick(['approved', 'token_id'])});
    if (tokenFamily === 'erc20') return set('allowance_grant_intent', {asset: token, owner: operator,
      family: tokenFamily, ...pick(['spender', 'amount'])});
    return set('approval_call_intent', {target: token, caller: operator,
      ...pick(['approved_address', 'second_argument'])});
  }
  if (name === 'setApprovalForAll' && eq(addr, (value) => value === 'bool'))
    return set('operator_grant_intent', {asset: token, owner: operator, family: tokenFamily,
      ...pick(['operator', 'approved'])});
  if (name === 'grantRole' && eq((value) => value === 'bytes32', addr))
    return set('role_grant_intent', {target: token, caller: operator, ...pick(['role', 'account'])});
  if (['transferFrom', 'safeTransferFrom'].includes(name) &&
      (eq(addr, addr, uint) || eq(addr, addr, uint, (value) => value === 'bytes') ||
       eq(addr, addr, uint, uint, (value) => value === 'bytes'))) {
    const fields = ['from', 'to'];
    if (types.length === 5 || tokenFamily === 'erc1155') fields.push('token_id', 'quantity');
    else if (tokenFamily === 'erc721' || types.length === 4) fields.push('token_id');
    else fields.push(tokenFamily === 'erc20' ? 'amount' : 'third_argument');
    return set('asset_transfer_intent', {asset: token, operator, family: tokenFamily, ...pick(fields)});
  }
  if (['transfer', 'safeTransfer'].includes(name) && eq(addr, uint))
    return set('asset_transfer_intent', {asset: token, family: tokenFamily, operator, from: operator,
      ...pick(['to', 'amount'])});
  if (name === 'deposit' && eq(uint, addr) && outputs(declaration).some((param) => uint(type(param))))
    return set('share_deposit_intent', {vault: token, caller: operator, ...pick(['assets', 'share_receiver'])});
  if (name === 'mint' && eq(addr, uint))
    return set('mint_call_intent', {asset: token, caller: operator, ...pick(['receiver', 'amount_or_token_id'])});
  if (name === 'mint' && eq(uint, addr))
    return set('share_mint_intent', {vault: token, caller: operator, ...pick(['shares', 'share_receiver'])});
  return null;
}

function assemblyIntent(node, frame, model) {
  const selectors = new Map([
    ['095ea7b3', ['approve', ['address', 'uint256'], 'safeApprove']],
    ['23b872dd', ['transferFrom', ['address', 'address', 'uint256'], 'safeTransferFrom']],
    ['a9059cbb', ['transfer', ['address', 'uint256'], 'safeTransfer']],
  ]);
  if (frame.owner?.contractKind !== 'library') return null;
  const params = formals(frame.decl);
  if (type(params[0]) !== 'address') return null;
  const yul = [...walk(node.AST)];
  const call = yul.find((part) => part.nodeType === 'YulFunctionCall' && part.functionName.name === 'call' &&
    part.arguments[1]?.name === params[0]?.name && part.arguments[2]?.value === '0');
  if (!call) return null;
  for (const part of yul) {
    if (part.nodeType !== 'YulFunctionCall' || part.functionName.name !== 'mstore') continue;
    const hex = part.arguments[1]?.value;
    if (typeof hex !== 'string' || !/^0x[0-9a-fA-F]+$/.test(hex)) continue;
    const selector = hex.slice(2, 10).toLowerCase();
    const match = selectors.get(selector);
    if (!match || !/^0*$/.test(hex.slice(10))) continue;
    const [name, types, wrapper] = match;
    if (frame.decl.name !== wrapper || params.slice(1).map(type).join(',') !== types.join(',')) continue;
    const result = callSemantics(null, frame.arguments.slice(1), frame.arguments[0], frame.execution,
      model, {name, types, family:'erc20'});
    return {...result, selector: '0x' + selector, selector_evidence: model.evidence(part),
      argument_binding: 'inferred_from_typed_wrapper_formals', calldata_layout_verified: false, call_node: call};
  }
  return null;
}

module.exports = {index, type, signature, formals, outputs, children, unique, expression,
  reduceValue, valKey, callSemantics, assemblyIntent};
