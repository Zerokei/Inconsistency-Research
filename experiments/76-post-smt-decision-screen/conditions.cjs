'use strict';

const { walk, nodes, inside, span, callable } = require('../73-smt-path-feasibility/ast.cjs');
const { resolve, internalType } = require('../71-forwarding-census/v5/smt/v2/dispatch.cjs');

const typeOf = (n) => n?.typeDescriptions?.typeString || '';
function kind(n) {
  const t = typeOf(n);
  if (/^mapping\(address\s*=>\s*bool\)/.test(t)) return 'address_bool_map';
  if (/^(address\b|contract )/.test(t)) return 'address';
  if (t === 'bool') return 'bool';
  if (/^(u?int|int_const)/.test(t)) return 'number';
  return 'other';
}

function negate(term) {
  if (term[0] === 'not') return term[1];
  if (term[0] === 'eq' || term[0] === 'ne') return [term[0] === 'eq' ? 'ne' : 'eq', ...term.slice(1)];
  if (term[0] === 'and' || term[0] === 'or') return [term[0] === 'and' ? 'or' : 'and', ...term.slice(1).map(negate)];
  return ['not', term];
}

const builtin = (n, name) => n?.nodeType === 'FunctionCall' && callable(n).name === name &&
  callable(n).typeDescriptions?.typeIdentifier?.startsWith('t_function_' + name);
const ops = { '==': 'eq', '!=': 'ne', '&&': 'and', '||': 'or', '>': 'gt', '<': 'lt', '>=': 'ge', '<=': 'le' };
const containsCaller = (term) => Array.isArray(term) && (term[0] === 'caller' || term.slice(1).some(containsCaller));

class LocalExpression {
  constructor(ctx, receiver, params) {
    this.ctx = ctx;
    this.receiver = receiver;
    this.params = params;
    this.aliases = new Map();
    this.refs = [];
  }
  alias(tag, type, id) {
    const k = tag + '/' + type;
    if (!this.aliases.has(k)) this.aliases.set(k, new Map());
    const names = this.aliases.get(k);
    if (!names.has(id)) names.set(id, names.size + 1);
    return [tag, type, names.get(id)];
  }
  term(n, env = new Map(), depth = 0) {
    if (!n || depth > 10) return ['opaque', 'other'];
    const sub = (p) => this.term(p, env, depth + 1);
    const t = kind(n);
    if (n.nodeType === 'Identifier') {
      if (n.name === 'this' && n.typeDescriptions?.typeIdentifier?.startsWith('t_contract')) return ['self'];
      if (env.has(n.referencedDeclaration)) return env.get(n.referencedDeclaration);
      const decl = this.ctx.byId.get(n.referencedDeclaration);
      if (decl?.stateVariable && !decl.constant) return this.alias('state', t, decl.id);
      if (this.params.has(n.referencedDeclaration)) return this.alias('arg', t, n.referencedDeclaration);
      return this.alias('opaque', t, n.referencedDeclaration);
    }
    if (n.nodeType === 'Literal') {
      const value = n.kind === 'bool' ? n.value : n.value === '0' ? 'zero' : n.value === '1' ? 'one' : 'other';
      return ['const', t, value];
    }
    if (n.nodeType === 'MemberAccess' && typeOf(n.expression) === 'msg' && n.memberName === 'sender') return ['caller'];
    if (n.nodeType === 'IndexAccess') return ['key', sub(n.baseExpression), sub(n.indexExpression)];
    if (n.nodeType === 'UnaryOperation' && n.operator === '!') return negate(sub(n.subExpression));
    if (n.nodeType === 'BinaryOperation' && ops[n.operator] && n.function == null) {
      return [ops[n.operator], sub(n.leftExpression), sub(n.rightExpression)];
    }
    if (n.nodeType === 'FunctionCall') {
      const args = n.arguments.map(sub);
      if (n.kind === 'typeConversion' && t === 'address' && args.length === 1) {
        return kind(n.arguments[0]) === 'address' ? args[0] : ['cast_address', args[0]];
      }
      const head = callable(n);
      if (internalType(head)) {
        const def = resolve(this.ctx, head, n, this.receiver)?.decl;
        const stmts = def?.body?.statements;
        if (def && ['pure', 'view'].includes(def.stateMutability) && !def.modifiers.length &&
            !n.names?.length && def.parameters.parameters.length === args.length &&
            stmts?.length === 1 && stmts[0].nodeType === 'Return') {
          this.refs.push(this.ctx.ref(def));
          const local = new Map(def.parameters.parameters.map((p, i) => [p.id, args[i]]));
          return this.term(stmts[0].expression, local, depth + 1);
        }
      }
      return [...this.alias('read', t, head.referencedDeclaration ?? n.id), ...args];
    }
    return [...this.alias('opaque', t, n.id), ...nodes(n).map(sub)];
  }
}

// A failure below nested ifs supplies a necessary condition to reach the marked site.
// An unrecognized statement supplies no such condition.
function rejects(stmt, ir) {
  if (!stmt) return null;
  if (stmt.nodeType === 'RevertStatement' || builtin(stmt.expression, 'revert')) return true;
  if (stmt.nodeType === 'Block') return stmt.statements.length === 1 ? rejects(stmt.statements[0], ir) : null;
  if (stmt.nodeType !== 'IfStatement') return null;
  const arms = [];
  for (const [branch, positive] of [[stmt.trueBody, true], [stmt.falseBody, false]]) {
    const failure = rejects(branch, ir);
    if (!failure) continue;
    const test = positive ? ir.term(stmt.condition) : negate(ir.term(stmt.condition));
    arms.push(failure === true ? test : ['and', test, failure]);
  }
  return arms.length === 2 ? ['or', ...arms] : arms[0] || null;
}

function entryGuards(spot, receiver) {
  const { ctx, func, site } = spot;
  const params = new Set(func.parameters.parameters.map((p) => p.id));
  const checks = [], gaps = new Set();
  function record(n, source, build) {
    const ir = new LocalExpression(ctx, receiver, params);
    const term = build(ir);
    if (term && containsCaller(term)) checks.push({ term, at: ctx.ref(n), source, reads: ir.refs });
  }
  function before(n, source, depth = 0) {
    const e = n.expression;
    if (builtin(e, 'require') || builtin(e, 'assert')) {
      record(e.arguments[0], source, (ir) => ir.term(e.arguments[0]));
    } else if (n.nodeType === 'IfStatement') {
      record(n, source, (ir) => {
        const fail = rejects(n, ir);
        return Array.isArray(fail) ? negate(fail) : null;
      });
    } else if (e?.nodeType === 'FunctionCall' && internalType(callable(e)) && depth < 3 && !e.arguments.length) {
      const def = resolve(ctx, callable(e), e, receiver)?.decl;
      if (def?.body && !def.modifiers.length && ['pure', 'view'].includes(def.stateMutability) &&
          !def.returnParameters.parameters.length && ![...walk(def.body)].some((d) =>
            ['Return', 'InlineAssembly', 'PlaceholderStatement'].includes(d.nodeType))) {
        for (const stmt of def.body.statements) before(stmt, source, depth + 1);
      }
    }
  }
  function prefix(n, target, source) {
    if (n === target) return;
    if (n.nodeType === 'Block' || n.nodeType === 'UncheckedBlock') {
      for (const stmt of n.statements) {
        if (inside(stmt, span(target)[0])) { prefix(stmt, target, source); break; }
        before(stmt, source);
      }
      return;
    }
    const child = nodes(n).find((c) => inside(c, span(target)[0]));
    if (!child) return;
    if (n.nodeType === 'IfStatement' && child !== n.condition) {
      record(n.condition, source, (ir) => child === n.trueBody ? ir.term(n.condition) : negate(ir.term(n.condition)));
    }
    prefix(child, target, source);
  }
  for (const mod of func.modifiers || []) {
    const def = resolve(ctx, mod.modifierName, mod, receiver)?.decl;
    const markers = def?.body ? [...walk(def.body)].filter((n) => n.nodeType === 'PlaceholderStatement') : [];
    if (!def || markers.length !== 1 || mod.arguments?.length) {
      gaps.add('unresolved_or_parameterized_modifier');
      continue;
    }
    prefix(def.body, markers[0], 'entry_modifier');
  }
  prefix(func.body, site, 'entry_body');
  return { checks, gaps: [...gaps] };
}

function directlyBound(t) {
  if (t[0] === 'key') return t[1][0] === 'state' && t[1][1] === 'address_bool_map' && t[2][0] === 'caller';
  return t[0] === 'eq' && [1, 2].some((i) =>
    t[i][0] === 'caller' && t[3 - i][0] === 'state' && t[3 - i][1] === 'address');
}
function compositionBound(t) {
  if (t[0] === 'and') return t.slice(1).some(compositionBound);
  if (t[0] === 'or') return t.slice(1).every(compositionBound);
  return directlyBound(t);
}

module.exports = { entryGuards, directlyBound, compositionBound };
