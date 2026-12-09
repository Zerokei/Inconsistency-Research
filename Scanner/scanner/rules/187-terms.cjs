'use strict';

const { spawnSync } = require('node:child_process');
const limits = require('../config/solver-limits.json').B3;
const { sha } = require('./73-ast.cjs');

class Gap extends Error {}
const bitSort = (bits) => '(_ BitVec ' + bits + ')';
const word = bitSort(256);
const literal = (number) => ({ id: '(_ bv' + BigInt(number) + ' 256)', sort: word, caller: false });
const bool = (value) => ({ id: String(value), sort: 'Bool', caller: false });

class Terms {
  constructor() {
    this.vars = new Map();
    this.defs = [];
    this.uf = false;
  }
  input(name, width, caller = false) {
    const sort = width === 'bool' ? 'Bool' : bitSort(width);
    if (!this.vars.has(name)) this.vars.set(name, sort);
    if (this.vars.get(name) !== sort) throw new Gap('incompatible input widths');
    const term = { id: name, sort, caller };
    return width === 'bool' || width === 256
      ? term
      : this.op('(_ zero_extend ' + (256 - width) + ')', word, term);
  }
  op(op, sort, ...args) {
    if (this.defs.length >= 12000) throw new Gap('term budget exceeded');
    const id = 'v' + this.defs.length;
    this.defs.push(
      '(define-fun ' +
        id +
        ' () ' +
        sort +
        ' (' +
        op +
        ' ' +
        args.map((a) => a.id).join(' ') +
        '))',
    );
    return { id, sort, caller: args.some((a) => a.caller) };
  }
  and(...args) {
    if (args.some((a) => a.id === 'false')) return bool(false);
    const rest = args.filter((a) => a.id !== 'true');
    return rest.length > 1 ? this.op('and', 'Bool', ...rest) : rest[0] || bool(true);
  }
  neg(a) {
    return this.op('not', 'Bool', a);
  }
  implies(a, b) {
    return a.id === 'true' ? b : this.op('=>', 'Bool', a, b);
  }
  eq(a, b) {
    return this.op('=', 'Bool', a, b);
  }
  ite(c, a, b) {
    if (a.sort !== b.sort) throw new Gap('incompatible branch sorts');
    if (c.id === 'true' || a.id === b.id) return a;
    if (c.id === 'false') return b;
    return this.op('ite', a.sort, c, a, b);
  }
  check(query) {
    const commands = ['(set-logic QF_UFBV)', '(set-option :timeout '+limits.smt_timeout_ms+')'];
    for (const [name, sort] of this.vars)
      commands.push('(declare-const ' + name + ' ' + sort + ')');
    if (this.uf) commands.push('(declare-fun codeSize (' + word + ') ' + word + ')');
    commands.push(...this.defs, '(assert ' + query.id + ')', '(check-sat)');
    const input = commands.join('\n') + '\n';
    const r = spawnSync('z3', ['-in'], {
      input,
      encoding: 'utf8',
      timeout: limits.z3_process_timeout_ms,
      maxBuffer: 2 ** 20,
    });
    if (r.error || r.status !== 0 || !/^(sat|unsat|unknown)$/.test(r.stdout.trim()))
      throw new Gap('solver unavailable or rejected formula');
    return { result: r.stdout.trim(), sha256: sha(input) };
  }
}
module.exports = { Gap, Terms, word, literal, bool };
