// Read the compiler AST for the straight-line marker fixture. Reject other constructs.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const solc = require('../../Scanner/node_modules/solc');

const filename = 'MarkBook.sol';
const source = fs.readFileSync(path.join(__dirname, filename), 'utf8');
const output = JSON.parse(solc.compile(JSON.stringify({
  language: 'Solidity', sources: { [filename]: { content: source } },
  settings: { outputSelection: { '*': { '': ['ast'] } } },
})));
const errors = (output.errors || []).filter(item => item.severity === 'error');
assert.deepEqual(errors, []);
const contract = output.sources[filename].ast.nodes.find(node => node.nodeType === 'ContractDefinition');
const marked = contract.nodes.find(node => node.nodeType === 'VariableDeclaration' && node.name === 'marked');

function lower(fn) {
  const params = fn.parameters.parameters;
  function operand(node) {
    if (node.nodeType === 'MemberAccess' && node.memberName === 'sender' &&
        node.expression.name === 'msg') return 'caller';
    const index = params.findIndex(param => param.id === node.referencedDeclaration);
    assert.ok(node.nodeType === 'Identifier' && index >= 0);
    return 'arg[' + index + ']';
  }
  return fn.body.statements.map(stmt => {
    assert.equal(stmt.nodeType, 'ExpressionStatement');
    const expr = stmt.expression;
    if (expr.nodeType === 'FunctionCall') {
      assert.equal(expr.expression.name, 'require');
      assert.equal(expr.arguments.length, 1);
      const test = expr.arguments[0];
      assert.equal(test.operator, '==');
      return ['EQ', operand(test.leftExpression), operand(test.rightExpression)];
    }
    assert.equal(expr.nodeType, 'Assignment');
    assert.equal(expr.operator, '=');
    const lhs = expr.leftHandSide;
    assert.equal(lhs.nodeType, 'IndexAccess');
    assert.equal(lhs.baseExpression.referencedDeclaration, marked.id);
    assert.equal(expr.rightHandSide.kind, 'bool');
    assert.equal(expr.rightHandSide.value, 'true');
    return ['MARK', 'self', operand(lhs.indexExpression)];
  });
}
const functions = Object.fromEntries(contract.nodes
  .filter(node => node.nodeType === 'FunctionDefinition')
  .map(fn => [fn.name, lower(fn)]));
process.stdout.write(JSON.stringify({ compiler: solc.version(), functions }));
