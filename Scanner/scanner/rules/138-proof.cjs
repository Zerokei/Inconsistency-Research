'use strict';

const {spawnSync} = require('node:child_process');
const limits = require('../config/solver-limits.json').D1;
const {Encoding: ScalarEncoding, invert} = require('./135-proof.cjs');
const {addressForm, memberTag} = require('./137-classify.cjs');

function scalar(name) {
  if (name === 'bool') return 'Bool';
  if (/^address(?: payable)?$/.test(name)) return 'u160';
  const match = /^(u?int)(\d*)$/.exec(name || '');
  return match && (match[1] === 'int' ? 'i' : 'u') + (match[2] || '256');
}
const sort = type => type === 'Bool' ? 'Bool' : '(_ BitVec ' + type.slice(1) + ')';
function both(left, right) {
  if (left === 'true') return right;
  if (right === 'true') return left;
  return '(and ' + left + ' ' + right + ')';
}

class Encoding extends ScalarEncoding {
  constructor(decl) {
    super(decl);
    this.reads = new Map();
    this.bounds = new WeakMap();
  }
  type(n) {
    return super.type(n) || (addressForm(n) || (n.nodeType === 'MemberAccess' && memberTag(n) === 'msg.sender')
      ? 'u160' : null);
  }
  container(n) {
    // Require compiler-backed binding and shape for reads. Syntax-only mode
    // still supports the narrow address fragment, as in the coverage probe.
    if (n.nodeType !== 'Identifier' || !n.typeDescriptions?.typeString) return null;
    const d = this.decl(n);
    return d?.nodeType === 'VariableDeclaration' ? d : null;
  }
  length(base, d) {
    const t = d?.typeName;
    if (t?.nodeType === 'ElementaryTypeName' && t.name === 'bytes')
      return this.atom('length:' + d.id, 'u256');
    if (t?.nodeType !== 'ArrayTypeName') return null;
    if (!t.length) return this.atom('length:' + d.id, 'u256');
    const fixed = /\[(\d+)\](?:\s+(?:storage|memory|calldata)\b.*)?$/.exec(base.typeDescriptions.typeString);
    return fixed ? '(_ bv' + BigInt(fixed[1]) + ' 256)' : null;
  }
  indexed(n, expected) {
    const base = n.baseExpression, d = this.container(base), t = d?.typeName;
    if (!n.indexExpression || this.type(n) !== expected || !t) return null;
    const array = t.nodeType === 'ArrayTypeName';
    const key = array ? 'u256' : t.nodeType === 'Mapping' && scalar(t.keyType.name);
    if (!key || scalar((array ? t.baseType : t.valueType)?.name) !== expected) return null;
    const index = this.term(n.indexExpression, key);
    if (!index) return null;
    if (array) {
      const length = this.length(base, d);
      if (!length) return null;
      this.bounds.set(n, '(bvult ' + index + ' ' + length + ')');
    }
    if (!this.reads.has(d.id))
      this.reads.set(d.id, {name:'read' + this.reads.size, key, value:expected});
    return '(' + this.reads.get(d.id).name + ' ' + index + ')';
  }
  term(n, expected) {
    if (!n) return null;
    const address = addressForm(n);
    if (address && expected === 'u160')
      return address === 'address(0)' ? '(_ bv0 160)' : this.atom('context:this', expected);
    if (n.nodeType === 'MemberAccess' && n.memberName === 'length' && expected === 'u256')
      return this.length(n.expression, this.container(n.expression));
    if (n.nodeType === 'IndexAccess') return this.indexed(n, expected);
    return super.term(n, expected);
  }
  defined(n) {
    // Solidity evaluates the right operand of && and || conditionally.
    if (n.nodeType === 'BinaryOperation') {
      const left = this.defined(n.leftExpression), right = this.defined(n.rightExpression);
      if (right !== 'true' && ['&&','||'].includes(n.operator)) {
        const value = this.term(n.leftExpression, 'Bool');
        const evaluates = n.operator === '&&' ? value : invert(value);
        return both(left, '(=> ' + evaluates + ' ' + right + ')');
      }
      return both(left, right);
    }
    if (n.nodeType === 'TupleExpression' && n.components.length === 1) return this.defined(n.components[0]);
    if (n.nodeType === 'UnaryOperation') return this.defined(n.subExpression);
    if (n.nodeType === 'IndexAccess') return both(this.defined(n.indexExpression), this.bounds.get(n) || 'true');
    return 'true';
  }
  predicate(n) {
    const value = this.term(n, 'Bool');
    return value && {value, defined:this.defined(n)};
  }
  declarations() {
    const declarations = [super.declarations()];
    for (const read of this.reads.values())
      declarations.push('(declare-fun ' + read.name + ' (' + sort(read.key) + ') ' + sort(read.value) + ')');
    return declarations.join('\n');
  }
}

function solve(queries) {
  if (!queries.length) return [];
  const script = queries.map(q => ['(reset)', '(set-logic QF_UFBV)', '(set-option :timeout '+limits.smt_timeout_ms+')', q.declarations,
    ...q.domain.map(p => '(assert ' + p + ')'), '(check-sat)', '(assert ' + q.reject + ')', '(check-sat)'].join('\n')).join('\n');
  const run = spawnSync('z3', ['-in'], {input:script, encoding:'utf8', timeout:limits.z3_process_timeout_ms ?? 0, maxBuffer:16*1024*1024});
  if (run.error || run.status !== 0) throw Error('Z3 failed: ' + (run.error || run.stdout.slice(0,500)));
  const replies = run.stdout.trim().split(/\s+/);
  if (replies.length !== 2*queries.length || replies.some(s => !['sat','unsat','unknown'].includes(s))) throw Error('Unexpected Z3 reply');
  return queries.map((_,i) => ({domain:replies[2*i], rejection:replies[2*i+1]}));
}
module.exports = {Encoding, solve, invert, both, addressForm};
