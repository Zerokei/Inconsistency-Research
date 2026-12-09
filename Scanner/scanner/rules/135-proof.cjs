'use strict';
// A deliberately bounded pure expression fragment. Unsupported nodes stay unknown.
const {spawnSync} = require('node:child_process');
const limits = require('../config/solver-limits.json').D1;

function typeOf(text) {
  if (/^bool$/.test(text)) return 'Bool';
  if (/^address(?: payable)?$/.test(text)) return 'u160';
  const match = /^(u?int)(\d*)$/.exec(text);
  if (match) return (match[1] === 'int' ? 'i' : 'u') + (match[2] || '256');
  return null;
}
const sort = t => t === 'Bool' ? 'Bool' : '(_ BitVec ' + t.slice(1) + ')';
const invert = term => '(not ' + term + ')';
const signed = type => type.startsWith('i');

function integer(n, decl, seen = new Set()) {
  if (!n) return null;
  if (n.nodeType === 'Literal' && n.kind === 'number' && !n.subdenomination && /^(?:\d+|0x[\da-f]+)$/i.test(n.value)) return BigInt(n.value);
  if (n.nodeType === 'Identifier') {
    const d = decl(n);
    if (d?.constant && !seen.has(d)) return integer(d.value, decl, new Set([...seen,d]));
  }
  if (n.nodeType === 'BinaryOperation' && ['+', '-', '*'].includes(n.operator)) {
    const l = integer(n.leftExpression, decl, seen), r = integer(n.rightExpression, decl, seen);
    if (l !== null && r !== null) {
      const v = n.operator === '+' ? l+r : n.operator === '-' ? l-r : l*r;
      const type = typeOf(n.typeDescriptions?.typeString);
      // Fold only in-range results. This is valid under checked and wrapping arithmetic.
      const width = type ? Number(type.slice(1)) - Number(signed(type)) : 256;
      if (v >= 0n && v < 1n << BigInt(width)) return v;
    }
  }
  return null;
}

class Encoding {
  constructor(decl) { this.decl = decl; this.symbols = new Map(); }
  type(n) {
    const d = n.nodeType === 'Identifier' && this.decl(n);
    return typeOf(n.typeDescriptions?.typeString || '') || typeOf(d?.typeName?.name || '');
  }
  atom(key, type) {
    if (!this.symbols.has(key)) this.symbols.set(key,{name:'x'+this.symbols.size,type});
    return this.symbols.get(key).name;
  }
  term(n, expected) {
    if (!n) return null;
    if (n.nodeType === 'TupleExpression' && n.components.length === 1) return this.term(n.components[0],expected);
    const type = this.type(n);
    const v = integer(n,this.decl);
    if (v !== null && expected !== 'Bool') {
      const bits = Number(expected.slice(1));
      if (v >= 0n && v < (1n << BigInt(bits-Number(signed(expected))))) return '(_ bv'+v+' '+bits+')';
      return null;
    }
    if (n.nodeType === 'Literal' && n.kind === 'bool' && expected === 'Bool') return n.value;
    if (n.nodeType === 'Identifier' && type === expected && this.decl(n))
      return this.atom('decl:'+this.decl(n).id,type);
    if (n.nodeType === 'MemberAccess' && n.expression.name === 'msg' && n.memberName === 'sender' && expected === 'u160')
      return this.atom('sender',expected);
    if (n.nodeType === 'UnaryOperation' && n.operator === '!' && expected === 'Bool') {
      const a = this.term(n.subExpression,'Bool'); return a && invert(a);
    }
    if (n.nodeType !== 'BinaryOperation' || expected !== 'Bool') return null;
    const op = n.operator, l = n.leftExpression, r = n.rightExpression;
    const boolean = op === '||' || op === '&&';
    const t = boolean ? 'Bool' : typeOf(n.commonType?.typeString || '') || this.type(l) || this.type(r) || 'u256';
    const ops = {'||':'or','&&':'and','==':'=','!=':'distinct'};
    for (const [sym,cmp] of [['>','gt'],['>=','ge'],['<','lt'],['<=','le']]) ops[sym] = (signed(t) ? 'bvs' : 'bvu')+cmp;
    if (!ops[op] || (t === 'Bool' && !['==','!=','&&','||'].includes(op))) return null;
    const a = this.term(l,t), b = this.term(r,t);
    return a && b ? '('+ops[op]+' '+a+' '+b+')' : null;
  }
  declarations() { return [...this.symbols.values()].map(x=>'(declare-const '+x.name+' '+sort(x.type)+')').join('\n'); }
}

// Query a local domain and its rejection branch independently. A locally
// consistent domain does not assert that the transaction can commit.
function solve(queries) {
  if (!queries.length) return [];
  const script = queries.map(q=>['(reset)','(set-logic QF_BV)','(set-option :timeout '+limits.smt_timeout_ms+')',q.declarations,
    ...q.domain.map(p=>'(assert '+p+')'),'(check-sat)','(assert '+q.reject+')','(check-sat)'].join('\n')).join('\n');
  const run = spawnSync('z3',['-in'],{input:script,encoding:'utf8',timeout:limits.z3_process_timeout_ms ?? 0, maxBuffer:16*1024*1024});
  if (run.error || run.status !== 0) throw Error('Z3 failed: '+(run.error || run.stdout.slice(0,400)));
  const replies = run.stdout.trim().split(/\s+/);
  if (replies.length !== queries.length*2 || replies.some(x=>!['sat','unsat','unknown'].includes(x))) throw Error('Invalid Z3 response');
  return queries.map((_,i)=>({domain:replies[i*2],rejection:replies[i*2+1]}));
}
module.exports = {Encoding, invert, solve};
