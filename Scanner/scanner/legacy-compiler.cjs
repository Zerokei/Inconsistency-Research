'use strict';

// Early solc-js returns a typed, ordered tree without the declaration references
// in the compact AST. Preserve its facts and byte offsets rather than inferring IDs.
const semver = require('semver');
function usesLegacyInterface(solc) {
  return !solc.compileStandardWrapper && semver.lt(solc.version().split('+')[0], '0.4.11');
}

function normalize(node, parent, host) {
  const kind = node.name, a = node.attributes || {};
  const n = {nodeType: kind, id: node.id, src: node.src};
  if (a.type) n.typeDescriptions = {typeString: a.type};
  if (Number.isInteger(a.referencedDeclaration)) n.referencedDeclaration = a.referencedDeclaration;
  const children = (node.children || []).map(child => normalize(child, kind, kind === 'ContractDefinition' ? a.name : host));
  switch (kind) {
    case 'SourceUnit': n.nodes = children; break;
    case 'ContractDefinition':
      Object.assign(n, {name: a.name, contractKind: a.isLibrary ? 'library' : 'contract',
        fullyImplemented: a.fullyImplemented, linearizedBaseContracts: a.linearizedBaseContracts,
        baseContracts: children.filter(c => c.nodeType === 'InheritanceSpecifier'),
        nodes: children.filter(c => c.nodeType !== 'InheritanceSpecifier')});
      break;
    case 'InheritanceSpecifier': [n.baseName, ...n.arguments] = children; break;
    case 'ParameterList': n.parameters = children; break;
    case 'FunctionDefinition':
    case 'ModifierDefinition': {
      const lists = children.filter(c => c.nodeType === 'ParameterList');
      Object.assign(n, {name: a.name, visibility: a.visibility, parameters: lists[0],
        modifiers: children.filter(c => c.nodeType === 'ModifierInvocation'), body: children.find(c => c.nodeType === 'Block')});
      if (kind === 'FunctionDefinition') Object.assign(n, {returnParameters: lists[1],
        isConstructor: a.name === host, kind: a.name === host ? 'constructor' : a.name ? 'function' : 'fallback',
        stateMutability: a.payable ? 'payable' : a.constant ? 'view' : 'nonpayable'});
      break;
    }
    case 'VariableDeclaration':
      Object.assign(n, {name: a.name, typeName: children[0], value: children[1], stateVariable: parent === 'ContractDefinition'});
      break;
    case 'Identifier': n.name = a.value; break;
    case 'UserDefinedTypeName':
    case 'ElementaryTypeName': n.name = a.name; break;
    case 'Literal': Object.assign(n, {kind: a.token, value: a.value, hexValue: a.hexvalue}); break;
    case 'ModifierInvocation': [n.modifierName, ...n.arguments] = children; break;
    case 'NewExpression': [n.typeName] = children; break;
    case 'FunctionCall': [n.expression, ...n.arguments] = children; break;
    case 'MemberAccess': [n.expression] = children; n.memberName = a.member_name; break;
    case 'Block': n.statements = children; break;
    case 'ExpressionStatement':
    case 'Return': [n.expression] = children; break;
    case 'IfStatement': [n.condition, n.trueBody, n.falseBody] = children; break;
    case 'Assignment': [n.leftHandSide, n.rightHandSide] = children; n.operator = a.operator; break;
    case 'BinaryOperation': [n.leftExpression, n.rightExpression] = children; n.operator = a.operator; break;
    case 'UnaryOperation': [n.subExpression] = children; n.operator = a.operator; break;
    case 'IndexAccess': [n.baseExpression, n.indexExpression] = children; break;
    default: n.name = a.name; n.children = children;
  }
  return n;
}

function compileLegacy(sources, settings, solc) {
  // This API takes only source units and the optimization switch.
  const extra = Object.keys(settings).filter(k => !['remappings', 'optimizer'].includes(k));
  const opt = settings.optimizer || {};
  if (extra.length || settings.remappings?.length || Object.keys(opt).some(k => !['enabled', 'runs'].includes(k))
      || (opt.enabled && opt.runs !== undefined && opt.runs !== 200)) {
    return {errors: ['旧版 solc 接口无法表达指定的编译设置']};
  }
  const inputs = Object.fromEntries(sources.map(s => [s.unit, s.text]));
  const output = solc.compile({sources: inputs}, opt.enabled ? 1 : 0);
  const errors = (output.errors || []).filter(e => !/^(?:.*?:\d+:\d+: )?Warning:/.test(e));
  if (errors.length) return {errors};
  const units = {};
  for (const source of sources) {
    const tree = output.sources?.[source.unit]?.AST;
    if (tree?.name !== 'SourceUnit') return {errors: ['原编译器未返回声明树 ' + source.unit]};
    const ast = normalize(tree);
    ast.src ||= '0:' + Buffer.byteLength(source.text) + ':' + output.sourceList.indexOf(source.unit);
    units[source.unit] = {ast};
  }
  return {sources: units};
}
module.exports = {usesLegacyInterface, compileLegacy};
