'use strict';

const { nodes, walk, inside, callable } = require('./73-ast.cjs');

function type(n) {
  return n?.typeDescriptions?.typeString || '';
}
function kind(t) {
  if (/\bstorage\b/.test(t)) return 'opaque';
  if (/\[[0-9]*\](?:\s|$)/.test(t)) return 'sequence';
  if (/^bool\b/.test(t)) return 'bool';
  if (/^(?:address\b|contract\s)/.test(t)) return 'address';
  if (/^(?:uint\d*\b|int_const\b)/.test(t)) return 'uint';
  if (/^struct\s/.test(t) && !t.includes('[')) return 'struct';
  if (/^(?:bytes|string)(?:\s|$)/.test(t)) return 'sequence';
  return 'opaque';
}
const composite = (v) => v && (v.kind === 'struct' || v.kind === 'sequence');
const scalar = (v) => v && ['uint', 'address', 'bool'].includes(v.kind);
const declaredKind = (d) => (d.storageLocation === 'storage' ? 'opaque' : kind(type(d)));
const number = (n) => ({ kind: 'uint', code: 'uint256(' + n + ')' });
const truth = (b) => ({ kind: 'bool', code: b ? 'true' : 'false' });
const ordinaryCall = (n) =>
  n.nodeType === 'FunctionCall' && !['structConstructorCall', 'typeConversion'].includes(n.kind);
function builtin(n, names) {
  if (n?.nodeType !== 'FunctionCall') return false;
  const called = callable(n);
  return (
    called.nodeType === 'Identifier' &&
    names.includes(called.name) &&
    called.typeDescriptions?.typeIdentifier?.startsWith('t_function_' + called.name)
  );
}
function exits(n) {
  if (!n) return false;
  if (['Return', 'RevertStatement', 'Throw'].includes(n.nodeType)) return true;
  if (n.nodeType === 'ExpressionStatement') return builtin(n.expression, ['revert']);
  if (n.nodeType === 'IfStatement') return exits(n.trueBody) && exits(n.falseBody);
  if (n.nodeType === 'Block' || n.nodeType === 'UncheckedBlock') {
    if ([...walk(n)].some((x) => ['InlineAssembly', 'Break', 'Continue'].includes(x.nodeType)))
      return false;
    return n.statements.some(exits);
  }
  return false;
}
function writes(n) {
  return (
    n &&
    [...walk(n)].some(
      (x) =>
        ordinaryCall(x) ||
        x.nodeType === 'Assignment' ||
        x.nodeType === 'InlineAssembly' ||
        (x.nodeType === 'UnaryOperation' && ['++', '--', 'delete'].includes(x.operator))
    )
  );
}

class Projection {
  constructor() {
    this.symbols = [];
    this.guards = [];
    this.frames = [];
    this.weakened = new Set();
  }
  fresh(k) {
    if (k === 'struct' || k === 'sequence') return { kind: k, fields: new Map() };
    if (!['uint', 'address', 'bool'].includes(k)) return null;
    const code = 'v' + this.symbols.length;
    this.symbols.push({ name: code, type: k === 'bool' ? 'bool' : 'uint256' });
    return { kind: k, code };
  }
  field(obj, name, k) {
    if (!obj.fields.has(name)) obj.fields.set(name, this.fresh(k));
    return obj.fields.get(name);
  }
  get(n) {
    return this.env.get(n.referencedDeclaration) || null;
  }
  expr(n) {
    if (!n) return null;
    const k = kind(type(n));
    switch (n.nodeType) {
      case 'Identifier':
        return this.get(n);
      case 'Literal': {
        if (n.kind === 'bool') return truth(n.value === 'true');
        if (n.kind === 'number' && !n.subdenomination && /^(?:[0-9]+|0x[0-9a-f]+)$/i.test(n.value)) {
          const value = BigInt(n.value);
          if (value < 1n << 256n)
            return { ...number(value.toString()), kind: k === 'address' ? 'address' : 'uint' };
        }
        if (['string', 'hexString', 'unicodeString'].includes(n.kind) && typeof n.hexValue === 'string') {
          return { kind: 'sequence', fields: new Map([['length', number(n.hexValue.length / 2)]]) };
        }
        return null;
      }
      case 'MemberAccess': {
        const obj = this.expr(n.expression);
        if (
          obj?.kind === 'struct' &&
          this.ctx.byId.get(n.referencedDeclaration)?.nodeType === 'VariableDeclaration'
        ) {
          return this.field(obj, n.memberName, k);
        }
        if (obj?.kind === 'sequence' && n.memberName === 'length') return this.field(obj, 'length', 'uint');
        return null;
      }
      case 'TupleExpression':
        return n.components.length === 1 && !n.isInlineArray ? this.expr(n.components[0]) : null;
      case 'FunctionCall': {
        const params = n.arguments;
        if (n.kind === 'typeConversion' && params.length === 1) {
          const v = this.expr(params[0]);
          // Address/contract casts preserve 160 bits. Never treat a narrowing
          // integer cast, even a syntactically similar one, as an identity.
          if (k === 'address' && (v?.kind === 'address' || v?.code === 'uint256(0)'))
            return { ...v, kind: 'address' };
          const a = /^uint(\d*)\b/.exec(type(params[0])),
            b = /^uint(\d*)\b/.exec(type(n));
          if (a && b && Number(a[1] || 256) <= Number(b[1] || 256) && v?.kind === 'uint') return v;
          if (
            k === 'sequence' &&
            v?.kind === 'sequence' &&
            /^(bytes|string)(?:\s|$)/.test(type(n)) &&
            /^(?:bytes|string|literal_string)/.test(type(params[0]))
          )
            return v;
        }
        if (n.kind === 'structConstructorCall') {
          const def = this.ctx.byId.get(n.expression.referencedDeclaration);
          if (def?.nodeType !== 'StructDefinition' || def.members.length !== params.length) return null;
          const obj = this.fresh('struct');
          params.forEach((a, i) => {
            const key = n.names?.length ? n.names[i] : def.members[i].name;
            const v = this.expr(a);
            const field = def.members.find((m) => m.name === key);
            if (field && v && v.kind === kind(type(field))) obj.fields.set(key, v);
          });
          return obj;
        }
        return null;
      }
      case 'UnaryOperation': {
        const a = this.expr(n.subExpression);
        return n.operator === '!' && n.function == null && a?.kind === 'bool'
          ? { kind: 'bool', code: '(!' + a.code + ')' }
          : null;
      }
      case 'BinaryOperation': {
        const op = n.operator;
        // Solidity permits user-defined operators. Their spelling is insufficient.
        if (n.function != null || !['==', '!=', '<', '>', '<=', '>=', '&&', '||'].includes(op)) return null;
        const a = this.expr(n.leftExpression),
          b = this.expr(n.rightExpression);
        if (!scalar(a) || !scalar(b)) return null;
        if (op === '&&' || op === '||') {
          if (a.kind !== 'bool' || b.kind !== 'bool') return null;
        } else if (a.kind === 'bool' || b.kind === 'bool') {
          if (a.kind !== b.kind || !['==', '!='].includes(op)) return null;
        }
        return { kind: 'bool', code: '(' + a.code + ' ' + op + ' ' + b.code + ')' };
      }
      default:
        return null;
    }
  }
  guard(n, positive) {
    if (!n) return;
    if (writes(n)) {
      this.weakened.add('impure_condition');
      return;
    }
    if (n.nodeType === 'UnaryOperation' && n.operator === '!' && n.function == null)
      return this.guard(n.subExpression, !positive);
    if (
      n.nodeType === 'BinaryOperation' &&
      n.function == null &&
      ((positive && n.operator === '&&') || (!positive && n.operator === '||'))
    ) {
      this.guard(n.leftExpression, positive);
      this.guard(n.rightExpression, positive);
      return;
    }
    const v = this.expr(n);
    if (v?.kind !== 'bool') {
      this.weakened.add('unrepresented_condition');
      return;
    }
    this.guards.push({
      at: this.ctx.ref(n),
      frame: this.frames.length - 1,
      expression: this.ctx.literal(n),
      positive,
      term: positive ? v.code : '(!' + v.code + ')',
    });
  }
  resetMemory() {
    for (const [id, v] of this.env) if (composite(v)) this.env.set(id, this.fresh(v.kind));
  }
  forget(id) {
    const n = this.ctx.byId.get(id);
    if (this.env.has(id)) this.env.set(id, this.fresh(declaredKind(n)));
  }
  effects(n) {
    if (!n) return;
    for (const x of walk(n)) {
      if (x.nodeType === 'InlineAssembly') {
        for (const id of this.env.keys()) this.forget(id);
        this.weakened.add('opaque_assembly');
        continue;
      }
      if (ordinaryCall(x) && !builtin(x, ['require', 'assert', 'revert'])) {
        this.resetMemory();
        this.weakened.add('opaque_call_effects');
      }
      let dest;
      if (x.nodeType === 'Assignment') dest = x.leftHandSide;
      if (x.nodeType === 'UnaryOperation' && ['++', '--', 'delete'].includes(x.operator))
        dest = x.subExpression;
      if (dest)
        for (const part of dest.nodeType === 'TupleExpression' ? dest.components : [dest]) {
          if (!part) continue;
          if (part.nodeType === 'Identifier') this.forget(part.referencedDeclaration);
          else this.resetMemory();
        }
    }
  }
  before(n) {
    if (!n) return;
    switch (n.nodeType) {
      case 'Block':
      case 'UncheckedBlock':
        for (const s of n.statements) this.before(s);
        break;
      case 'VariableDeclarationStatement': {
        this.effects(n.initialValue);
        const parts = n.declarations.length === 1 ? [n.initialValue] : n.initialValue?.components || [];
        n.declarations.forEach((d, i) => {
          if (!d) return;
          const value = !writes(n.initialValue) ? this.expr(parts[i]) : null;
          const k = declaredKind(d);
          this.env.set(d.id, value && value.kind === k ? value : this.fresh(k));
        });
        break;
      }
      case 'ExpressionStatement': {
        const e = n.expression;
        if (builtin(e, ['require', 'assert'])) {
          if (e.arguments.some(writes)) this.effects(e);
          else this.guard(e.arguments[0], true);
        } else if (
          e.nodeType === 'Assignment' &&
          e.leftHandSide.nodeType === 'Identifier' &&
          this.env.has(e.leftHandSide.referencedDeclaration) &&
          e.operator === '=' &&
          !writes(e.rightHandSide)
        ) {
          const dest = e.leftHandSide;
          const k = declaredKind(this.ctx.byId.get(dest.referencedDeclaration)),
            value = this.expr(e.rightHandSide);
          this.env.set(dest.referencedDeclaration, value && value.kind === k ? value : this.fresh(k));
        } else this.effects(e);
        break;
      }
      case 'IfStatement': {
        this.effects(n.condition);
        const a = exits(n.trueBody),
          b = exits(n.falseBody);
        if (a !== b) {
          this.guard(n.condition, !a);
          this.before(a ? n.falseBody : n.trueBody);
        } else {
          this.effects(n.trueBody);
          this.effects(n.falseBody);
        }
        break;
      }
      default:
        this.effects(n);
    }
  }
  // Follow the selected source occurrence. Conditions after the site, and
  // conditions applying to only one incoming branch at a join, are never added.
  descend(n, pos) {
    if (n === this.site) return;
    if (n.nodeType === 'Block' || n.nodeType === 'UncheckedBlock') {
      for (const s of n.statements) {
        if (inside(s, pos)) {
          this.descend(s, pos);
          return;
        }
        this.before(s);
      }
      throw Error('unmapped_block');
    }
    if (n.nodeType === 'IfStatement' || n.nodeType === 'Conditional') {
      const c = n.condition,
        a = n.trueBody || n.trueExpression,
        b = n.falseBody || n.falseExpression;
      if (inside(c, pos)) {
        this.descend(c, pos);
        return;
      }
      this.effects(c);
      if (a && inside(a, pos)) {
        this.guard(c, true);
        this.descend(a, pos);
        return;
      }
      if (b && inside(b, pos)) {
        this.guard(c, false);
        this.descend(b, pos);
        return;
      }
      throw Error('unmapped_branch');
    }
    if (['ForStatement', 'WhileStatement', 'DoWhileStatement'].includes(n.nodeType)) {
      this.effects(n);
      this.weakened.add('loop_overapproximation');
      if (n.nodeType !== 'DoWhileStatement' && n.body && inside(n.body, pos)) this.guard(n.condition, true);
    }
    if (n.nodeType === 'TryStatement') {
      this.effects(n);
      this.weakened.add('try_overapproximation');
    }
    if (
      n.nodeType === 'BinaryOperation' &&
      ['&&', '||'].includes(n.operator) &&
      inside(n.rightExpression, pos)
    ) {
      this.effects(n.leftExpression);
      this.guard(n.leftExpression, n.operator === '&&');
      this.descend(n.rightExpression, pos);
      return;
    }
    const children = nodes(n);
    const chosen = children.filter((c) => inside(c, pos));
    if (chosen.length !== 1) throw Error('unmapped_expression');
    // Solidity does not specify a general evaluation order for sibling operands.
    // Havoc their possible writes rather than imposing an order on the trace.
    for (const c of children) if (c !== chosen[0]) this.effects(c);
    this.descend(chosen[0], pos);
  }
  bind(spot, nextSpot) {
    const { site, frame, ctx } = spot;
    const head = callable(site),
      def = ctx.byId.get(head.referencedDeclaration);
    const formals = nextSpot.func.parameters.parameters;
    if (def?.nodeType !== 'FunctionDefinition') throw Error('unresolved_callee_declaration');
    const across = Boolean(frame.dispatch);
    if (across) {
      const d = frame.dispatch;
      if (
        d.binding !== 'conditional_abi_match' ||
        nextSpot.ctx.sha !== d.implementation_source ||
        nextSpot.owner.name !== d.implementation_declaration ||
        def.name !== nextSpot.func.name ||
        nextSpot.ctx.ref(nextSpot.func).line !== d.implementation_line ||
        def.functionSelector !== nextSpot.func.functionSelector ||
        !def.functionSelector
      )
        throw Error('unresolved_interface_binding');
    } else if (ctx !== nextSpot.ctx || def.id !== nextSpot.func.id) throw Error('unresolved_call_binding');
    let args = site.arguments.slice();
    if (site.names?.length) {
      const byName = new Map(site.names.map((n, i) => [n, args[i]]));
      args = def.parameters.parameters.map((p) => byName.get(p.name));
      if (args.some((a) => !a)) throw Error('unresolved_named_arguments');
    }
    if (
      formals.length === args.length + 1 &&
      nextSpot.owner.contractKind === 'library' &&
      head.nodeType === 'MemberAccess'
    ) {
      args.unshift(head.expression);
    }
    if (args.length !== formals.length) throw Error('unresolved_arity');
    // Computing the receiver or call options can also mutate an argument. Solidity
    // leaves the relative evaluation order of these sibling expressions open.
    const uncertain = writes(site.expression) || args.some(writes);
    if (uncertain) this.weakened.add('side_effecting_argument_list');
    return args.map((arg, i) => {
      let v = uncertain ? null : this.expr(arg);
      if (across && v?.kind === 'struct') v = null; // ABI tuple field names can differ.
      const k = declaredKind(formals[i]);
      if (v && v.kind !== k) v = null;
      this.frames.at(-1).arguments.push({
        formal: formals[i].name,
        actual: ctx.literal(arg),
        at: ctx.ref(arg),
        bound: Boolean(v),
      });
      return v;
    });
  }
  path(spots) {
    let actual = [];
    for (let i = 0; i < spots.length; i++) {
      const s = spots[i];
      this.ctx = s.ctx;
      this.site = s.site;
      this.frames.push({
        sha: s.ctx.sha,
        declaration: s.frame.declaration,
        signature: s.frame.function,
        line: s.frame.line,
        byte: s.pos,
        dispatch: s.frame.dispatch?.binding || null,
        arguments: [],
      });
      this.env = new Map(
        s.func.parameters.parameters.map((d, j) => [d.id, actual[j] || this.fresh(declaredKind(d))])
      );
      if (s.func.modifiers?.length) {
        this.weakened.add('modifier_not_assumed');
        this.resetMemory();
        for (const m of s.func.modifiers) {
          const mod = this.ctx.byId.get(m.modifierName?.referencedDeclaration);
          const body = mod?.body ? [...walk(mod.body)] : [];
          if (
            body.filter((n) => n.nodeType === 'PlaceholderStatement').length !== 1 ||
            body.some((n) =>
              ['InlineAssembly', 'WhileStatement', 'DoWhileStatement', 'ForStatement'].includes(n.nodeType)
            )
          ) {
            for (const id of this.env.keys()) this.forget(id);
          }
          this.effects(m);
        }
      }
      this.descend(s.func.body, s.pos);
      if (i + 1 < spots.length) actual = this.bind(s, spots[i + 1]);
    }
    const terms = [...new Set(this.guards.map((g) => g.term))];
    const used = new Set(terms.flatMap((t) => t.match(/\bv\d+\b/g) || []));
    const symbols = this.symbols.filter((s) => used.has(s.name));
    return {
      frames: this.frames,
      guards: this.guards,
      terms,
      symbols,
      weakened: [...this.weakened].sort(),
    };
  }
}
module.exports = { Projection };
