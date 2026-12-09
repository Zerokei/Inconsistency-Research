'use strict';

const { Completion } = require('../../../../74-smt-normal-return/completion.cjs');
const { Gap } = require('../../../../74-smt-normal-return/sources.cjs');
const { nodes, walk, span, inside, callable } = require('../../../../73-smt-path-feasibility/ast.cjs');
const { internalType, receivers, resolve } = require('./dispatch.cjs');

const type = (n) => n?.typeDescriptions?.typeString || '';
const bool = (code) => ({ kind: 'bool', code });
const loop = (n) => ['ForStatement', 'WhileStatement', 'DoWhileStatement'].includes(n.nodeType);
const TESTS = new Set(['==', '!=', '<', '>', '<=', '>=', '&&', '||']);
const MUTATIONS = new Set(['++', '--', 'delete']);
const simple = (n) => ![...walk(n)].some((p) => p.nodeType === 'Assignment' || p.function != null ||
  (p.nodeType === 'UnaryOperation' && MUTATIONS.has(p.operator)) || ordinaryCall(p));
function ordinaryCall(n) {
  return n?.nodeType === 'FunctionCall' && !['typeConversion', 'structConstructorCall'].includes(n.kind);
}
function builtin(n, names) {
  return n?.nodeType === 'FunctionCall' &&
    names.some((name) => callable(n).typeDescriptions?.typeIdentifier?.startsWith('t_function_' + name) &&
      callable(n).name === name);
}
function scalarKind(n) {
  const t = type(n);
  if (/^bool$/.test(t)) return 'bool';
  if (/^(?:uint\d*|int_const \d+)$/.test(t)) return 'uint';
  if (/^(?:address(?: payable)?|contract [\w.]+)$/.test(t)) return 'address';
  return null;
}
function readOnlyCall(n) {
  return ordinaryCall(n) && /^(?:t_function_internal|t_function_external)_(?:view|pure)(?:\$|_|$)/
    .test(callable(n).typeDescriptions?.typeIdentifier || '') &&
    n.arguments.every((a) => simple(a) && scalarKind(a)) && simple(n.expression);
}
const readOnly = (n) => ![...walk(n)].some((p) => p.nodeType === 'Assignment' || p.function != null ||
  (p.nodeType === 'UnaryOperation' && MUTATIONS.has(p.operator)) || (ordinaryCall(p) && !readOnlyCall(p)));
const hasRead = (n) => [...walk(n)].some(readOnlyCall);
const copied = (s) => ({ ...s, env: structuredClone(s.env), terms: s.terms.slice() });

function alternatives(states) {
  const paths = [...new Set(states.map((s) => {
    const terms = [...new Set(s.terms)].filter((t) => t !== 'true');
    if (terms.includes('false')) return 'false';
    return terms.length ? '(' + terms.join(' && ') + ')' : 'true';
  }))].filter((t) => t !== 'false');
  if (paths.includes('true')) return 'true';
  return paths.length ? '(' + paths.join(' || ') + ')' : 'false';
}

class Conditions extends Completion {
  constructor(budget) {
    super(budget);
    this.assumedReceivers = new Map();
  }

  resolved(ref, node) {
    const chosen = resolve(this.ctx, ref, node, this.receiver);
    if (chosen?.runtime) {
      const at = this.ctx.ref(chosen.runtime);
      const key = this.index + ':' + at.sha + ':' + at.byte;
      this.assumedReceivers.set(key, { frame: this.index, contract: chosen.runtime.name, at });
    }
    return chosen?.decl;
  }

  expr(n) {
    if (n?.nodeType === 'MemberAccess' && n.memberName === 'value' && type(n.expression) === 'msg')
      return this.messageValue;
    return super.expr(n);
  }

  indirectControl(n, seen = new Set()) {
    for (const part of walk(n)) {
      if (part.function != null && ['UnaryOperation', 'BinaryOperation'].includes(part.nodeType)) return true;
      if (part.nodeType === 'InlineAssembly' && (!part.AST || [...walk(part.AST)].some((y) =>
        y.nodeType === 'YulFunctionCall' && (['return', 'stop', 'selfdestruct'].includes(y.functionName.name) ||
          y.functionName.name.startsWith('verbatim_'))))) return true;
      if (builtin(part, ['selfdestruct', 'suicide'])) return true;
      if (!ordinaryCall(part) || !internalType(callable(part))) continue;
      const def = this.resolved(callable(part), part);
      if (!def?.body) return true;
      if (seen.has(def.id)) continue;
      seen.add(def.id);
      if (this.indirectControl(def.body, seen)) return true;
      for (const invocation of def.modifiers || []) {
        const mod = this.resolved(invocation.modifierName, invocation);
        if (!mod?.body || this.indirectControl(invocation, seen) || this.indirectControl(mod.body, seen)) return true;
      }
    }
    return false;
  }

  helper(call, decl, state) {
    this.env = state.env;
    const args = call.arguments.map((a) => this.expr(a));
    const local = { env: new Map(), terms: state.terms.slice(), returned: false };
    decl.parameters.parameters.forEach((d, i) => this.bindDeclaration(local, d, args[i]));
    this.slots(decl).forEach((d) => this.bindDeclaration(local, d, null));
    this.event('resolved_helper', call, decl.name);
    this.helpers.push(decl.id);
    const prior = this.replacements;
    this.replacements = new Map();
    let outcomes;
    try { outcomes = this.statement(decl.body, local); }
    finally { this.replacements = prior; this.helpers.pop(); }
    return outcomes.map((outcome) => {
      const s = copied(state);
      this.env = s.env;
      this.resetMemory();
      s.terms = outcome.terms;
      const named = this.slots(decl).map((d) => outcome.env.get(d.id));
      const value = outcome.explicitReturn ? outcome.value : named.length === 1 ? named[0] : { parts: named };
      return { s, value };
    });
  }

  evaluate(e, s) {
    if (!e || this.replacements.has(e)) return super.evaluate(e, s);
    if (e.nodeType === 'UnaryOperation' && e.operator === '!' && hasRead(e) && readOnly(e)) {
      return this.evaluate(e.subExpression, s).map(({ s: state, value }) =>
        ({ s: state, value: value?.kind === 'bool' ? bool('(!' + value.code + ')') : null }));
    }
    if (e.nodeType === 'BinaryOperation' && TESTS.has(e.operator) && hasRead(e) && readOnly(e))
      return this.readBinary(e, s);
    if (ordinaryCall(e)) {
      const head = callable(e);
      if (internalType(head) && (head.nodeType === 'Identifier' || head.expression?.name === 'super')) {
        const decl = this.resolved(head, e);
        if (decl?.body && !decl.modifiers?.length && !e.names?.length &&
          decl.parameters.parameters.length === e.arguments.length && e.arguments.every((a) => simple(a) || this.replacements.has(a)) &&
          !this.helpers.includes(decl.id) && this.helpers.length < this.budget.helper_depth)
          return this.helper(e, decl, s);
      }
      const result = super.evaluate(e, s);
      const kind = scalarKind(e);
      // Keep successful read-only calls as source-bound, unconstrained values.
      // No equality is inferred across invocations or storage epochs.
      if (kind && readOnlyCall(e)) return result.map((out) => ({ ...out, value: out.value || this.fresh(kind) }));
      return result;
    }
    return super.evaluate(e, s);
  }

  readBinary(e, s) {
    return this.evaluate(e.leftExpression, s).flatMap(({ s: state, value: left }) => {
      if (e.operator === '&&' || e.operator === '||') {
        const lhs = left?.kind === 'bool' ? left : this.fresh('bool');
        const requireLeft = e.operator === '&&';
        const skip = copied(state);
        skip.terms.push(requireLeft ? '(!' + lhs.code + ')' : lhs.code);
        state.terms.push(requireLeft ? lhs.code : '(!' + lhs.code + ')');
        return [{ s: skip, value: bool(requireLeft ? 'false' : 'true') }, ...this.evaluate(e.rightExpression, state)];
      }
      return this.evaluate(e.rightExpression, state).map(({ s: next, value: right }) => ({
        s: next,
        value: left?.code && right?.code && left.kind === right.kind
          ? bool('(' + left.code + ' ' + e.operator + ' ' + right.code + ')') : null,
      }));
    });
  }

  prefixCondition(n, states, env) {
    this.env = env;
    const term = alternatives(states);
    if (term === 'true') return;
    this.guards.push({ at: this.ctx.ref(n), frame: this.index, stage: this.stage,
      expression: this.ctx.literal(n), positive: true, term });
  }

  guard(n, positive) {
    if (!n || !hasRead(n) || !readOnly(n)) return super.guard(n, positive);
    const env = this.env;
    const states = this.evaluate(n, { env: structuredClone(env), terms: [], returned: false }).map(({ s, value }) => {
      if (value?.kind === 'bool') s.terms.push(positive ? value.code : '(!' + value.code + ')');
      return s;
    });
    this.prefixCondition(n, states, env);
  }

  before(n) {
    const e = n?.expression;
    if (builtin(e, ['require', 'assert']) && e.arguments.slice(1).every(simple) &&
      hasRead(e.arguments[0]) && readOnly(e.arguments[0])) {
      this.guard(e.arguments[0], true);
      this.effects(e);
      return;
    }
    // A modifier's body must reach the placeholder. The normal alternatives
    // of a preceding structured branch give a necessary condition for doing so.
    if (this.stage === 'modifier_before' && n?.nodeType === 'IfStatement' &&
      ![...walk(n)].some((part) => loop(part) || ['Break', 'Continue', 'PlaceholderStatement'].includes(part.nodeType))) {
      const env = this.env;
      const outcomes = this.statement(n, { env: structuredClone(env), terms: [], returned: false });
      this.prefixCondition(n, outcomes.filter((s) => !s.returned), env);
      this.effects(n);
      return;
    }
    super.before(n);
  }

  statement(n, s) {
    const e = n?.nodeType === 'ExpressionStatement' ? n.expression : null;
    // A write to a memory/index element can invalidate composites while leaving
    // a sibling Solidity scalar (such as the call status) precisely assigned.
    if (e?.nodeType === 'Assignment' && e.operator === '=' && e.leftHandSide.nodeType === 'TupleExpression' &&
      this.replacements.has(e.rightHandSide) && e.leftHandSide.components.some((p) => p?.nodeType === 'IndexAccess') &&
      e.leftHandSide.components.every((p) => !p || p.nodeType === 'Identifier' ||
        (p.nodeType === 'IndexAccess' && p.baseExpression.nodeType === 'Identifier' && simple(p.indexExpression)))) {
      const value = this.replacements.get(e.rightHandSide);
      this.env = s.env;
      this.resetMemory();
      e.leftHandSide.components.forEach((p, i) => {
        if (p?.nodeType === 'Identifier' && s.env.has(p.referencedDeclaration))
          this.bindDeclaration(s, this.ctx.byId.get(p.referencedDeclaration), value?.parts?.[i]);
      });
      return [s];
    }
    return super.statement(n, s);
  }

  after(root, site, states) {
    if (root !== site && inside(root, span(site)[0])) {
      let here = root;
      let enclosing = null;
      while (here && here !== site) {
        if (loop(here)) {
          if (enclosing) return super.after(root, site, states);
          enclosing = here;
        }
        here = nodes(here).find((child) => inside(child, span(site)[0]));
      }
      if (here === site && enclosing?.body && inside(enclosing.body, span(site)[0]) &&
        ![...walk(enclosing.body)].some((p) => ['Return', 'Break', 'Continue'].includes(p.nodeType))) {
        const afterIteration = super.after(enclosing.body, site, states);
        this.event('selected_iteration_checked', enclosing);
        // The current iteration is tied to the marked site. Remaining
        // iterations are still abstracted, including the final accumulator.
        return super.after(root, enclosing, afterIteration);
      }
    }
    return super.after(root, site, states);
  }

  prepare(spots) {
    const runtime = receivers(spots);
    let actual = [];
    let sender;
    let messageValue;
    return spots.map((spot, index) => {
      const { ctx, func, site } = spot;
      this.index = index;
      this.ctx = ctx;
      this.receiver = runtime[index];
      const previous = spots[index - 1];
      if (!previous || previous.frame.dispatch || !internalType(callable(previous.site))) {
        sender = this.fresh('address');
        messageValue = this.fresh('uint');
      }
      this.sender = sender;
      this.messageValue = messageValue;
      this.frames.push({ arguments: [], modifiers: [], return_checked: false });
      this.env = new Map();
      func.parameters.parameters.forEach((d, i) => this.bindDeclaration({ env: this.env }, d, actual[i]));
      this.slots(func).forEach((d) => this.bindDeclaration({ env: this.env }, d, null));
      const mods = [];
      for (const invocation of func.modifiers || []) {
        const def = this.resolved(invocation.modifierName, invocation);
        if (def?.nodeType !== 'ModifierDefinition') throw new Gap('unresolved_modifier');
        const markers = [...walk(def.body)].filter((n) => n.nodeType === 'PlaceholderStatement');
        if (markers.length !== 1) throw new Gap('modifier_placeholder_count');
        const [marker] = markers;
        if ([...walk(def.body)].some((n) => loop(n) && inside(n, span(marker)[0])))
          throw new Gap('repeated_modifier_placeholder');
        const args = invocation.arguments || [];
        if (args.length !== def.parameters.parameters.length) throw new Gap('modifier_argument_count');
        const safeArgs = args.every(simple);
        if (!safeArgs) this.effects(invocation);
        def.parameters.parameters.forEach((d, j) => this.bindDeclaration({ env: this.env }, d, safeArgs ? this.expr(args[j]) : null));
        this.stage = 'modifier_before';
        this.frames.at(-1).modifiers.push({ name: def.name, invocation: ctx.ref(invocation), definition: ctx.ref(def) });
        this.site = marker;
        this.descend(def.body, span(marker)[0]);
        mods.push({ def, marker });
      }
      this.stage = 'prefix';
      this.site = site;
      this.descend(func.body, spot.pos);
      const next = spots[index + 1];
      if (next) {
        const head = callable(site);
        if (internalType(head) && !spot.frame.dispatch && (ctx.byId.get(head.referencedDeclaration)?.virtual || head.expression?.name === 'super')) {
          const def = this.resolved(head, site);
          if (def?.id !== next.func.id || ctx !== next.ctx) throw new Gap('unresolved_trace_dispatch');
        }
        actual = this.bind(spot, next);
      }
      return { spot, sender, messageValue, receiver: this.receiver, mods, env: new Map(this.env) };
    });
  }

  finish(frame, result) {
    this.receiver = frame.receiver;
    this.messageValue = frame.messageValue;
    return super.finish(frame, result);
  }
}

module.exports = { Conditions };
