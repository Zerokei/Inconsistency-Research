'use strict';

const { Projection } = require('../73-smt-path-feasibility/slice.cjs');
const { walk, nodes, span, callable } = require('../73-smt-path-feasibility/ast.cjs');
const { Gap } = require('./sources.cjs');

const bool = (code) => ({ kind: 'bool', code });
const type = (n) => n?.typeDescriptions?.typeString || '';
function kind(n) {
  const t = type(n);
  if (n?.storageLocation === 'storage' || /\bstorage\b/.test(t)) return 'opaque';
  if (/\[[0-9]*\](?:\s|$)/.test(t) || /^(bytes|string)(?:\s|$)/.test(t)) return 'sequence';
  if (/^bool\b/.test(t)) return 'bool';
  if (/^(address\b|contract )/.test(t)) return 'address';
  if (/^(uint\d*\b|int_const\b)/.test(t)) return 'uint';
  if (/^struct /.test(t)) return 'struct';
  return 'opaque';
}
const block = (n) => ['Block', 'UncheckedBlock'].includes(n.nodeType);
const loop = (n) => ['ForStatement', 'WhileStatement', 'DoWhileStatement'].includes(n.nodeType);
const built = (e, names) => e?.nodeType === 'FunctionCall' &&
  names.some((name) => callable(e).name === name && callable(e).typeDescriptions?.typeIdentifier?.startsWith('t_function_' + name));
const pureExpr = (e) => ![...walk(e)].some((n) => n.nodeType === 'Assignment' ||
  (n.nodeType === 'UnaryOperation' && ['++', '--', 'delete'].includes(n.operator)) ||
  (n.nodeType === 'FunctionCall' && !['typeConversion', 'structConstructorCall'].includes(n.kind)) ||
  n.function != null);

function ancestry(root, target) {
  if (root === target) return [root];
  const [pos, end] = span(target);
  for (const child of nodes(root)) {
    const [a, b] = span(child);
    if (a <= pos && end <= b) {
      const found = ancestry(child, target);
      if (found) return [root, ...found];
    }
  }
  return null;
}

function copy(state) {
  // Composite fields are populated lazily. A branch must not mutate its sibling's bindings.
  return { ...state, env: structuredClone(state.env), terms: state.terms.slice() };
}
function conjunction(terms) {
  const distinct = [...new Set(terms)].filter((t) => t !== 'true');
  if (distinct.includes('false')) return 'false';
  return !distinct.length ? 'true' : '(' + distinct.join(' && ') + ')';
}
function disjunction(terms) {
  const distinct = [...new Set(terms)].filter((t) => t !== 'false');
  if (distinct.includes('true')) return 'true';
  return !distinct.length ? 'false' : '(' + distinct.join(' || ') + ')';
}

class Completion extends Projection {
  constructor(budget) {
    super();
    this.budget = budget;
    this.events = new Map();
    this.replacements = new Map();
    this.summaries = [];
    this.helpers = [];
    this.stage = 'entry';
    this.steps = 0;
  }
  event(kind, node, expression) {
    const at = this.ctx.ref(node);
    const key = [this.index, this.stage, kind, at.sha, at.byte].join('|');
    if (!this.events.has(key)) this.events.set(key, { frame: this.index, stage: this.stage, kind, at,
      ...(expression ? { expression } : {}) });
  }
  expr(n) {
    if (!n) return null;
    if (this.replacements.has(n)) return this.replacements.get(n);
    if (n.nodeType === 'MemberAccess' && n.memberName === 'sender' && type(n.expression) === 'msg') return this.sender;
    if ((n.nodeType === 'Identifier' && this.ctx.byId.get(n.referencedDeclaration)?.stateVariable) ||
        (['IndexAccess', 'MemberAccess'].includes(n.nodeType) && /\bstorage\b|^mapping\(/.test(type(n.baseExpression || n.expression)))) {
      // Each read has its own symbolic value. No storage equality is assumed across a write or a reentrant call.
      return this.fresh(kind(n));
    }
    return super.expr(n);
  }
  guard(n, positive) {
    const start = this.guards.length;
    super.guard(n, positive);
    for (const g of this.guards.slice(start)) { g.frame = this.index; g.stage = this.stage; }
  }
  property(n, s, positive = true) {
    this.env = s.env;
    const value = pureExpr(n) || this.replacements.has(n) ? this.expr(n) : null;
    this.event(value?.kind === 'bool' ? 'condition' : 'abstract_condition', n, this.ctx.literal(n));
    if (value?.kind !== 'bool') return true; // both outcomes remain possible
    const t = value.code;
    if (t === 'true' || t === 'false') return (t === 'true') === positive;
    s.terms.push(positive ? t : '(!' + t + ')');
    return true;
  }
  havoc(s, n) { this.env = s.env; this.effects(n); }
  bindDeclaration(s, d, value) {
    if (d) s.env.set(d.id, value && value.kind === kind(d) ? value : this.fresh(kind(d)));
  }
  slots(n) { return n.returnParameters?.parameters || []; }
  indirectControl(n, visited = new Set()) {
    // A successful assembly RETURN in an internal call can skip *all* Solidity
    // continuations in its EVM frame. Opaque calls with this possibility fail open.
    for (const part of walk(n)) {
      if (part.function != null && ['UnaryOperation', 'BinaryOperation'].includes(part.nodeType)) return true;
      if (part.nodeType === 'InlineAssembly' && (!part.AST ||
        [...walk(part.AST)].some((y) => y.nodeType === 'YulFunctionCall' &&
          (['return', 'stop', 'selfdestruct'].includes(y.functionName.name) || y.functionName.name.startsWith('verbatim_'))))) return true;
      if (built(part, ['selfdestruct', 'suicide'])) return true;
      if (part.nodeType !== 'FunctionCall' || !callable(part).typeDescriptions?.typeIdentifier?.startsWith('t_function_internal')) continue;
      const def = this.ctx.byId.get(callable(part).referencedDeclaration);
      if (!def?.body || def.virtual || def.modifiers?.length) return true;
      if (!visited.has(def.id)) {
        visited.add(def.id);
        if (this.indirectControl(def.body, visited)) return true;
      }
    }
    return false;
  }
  // Evaluate an expression as a condition for normal return. Exact local
  // helpers are entered with actual arguments. Other external outcomes stay open.
  evaluate(e, s) {
    this.env = s.env;
    if (!e) return [{ s, value: null }];
    if (this.replacements.has(e)) return [{ s, value: this.replacements.get(e) }];
    if (pureExpr(e)) return [{ s, value: this.expr(e) }];
    if (e.nodeType === 'TupleExpression' && e.components.every((x) => !x || pureExpr(x) || this.replacements.has(x))) {
      return [{ s, value: { parts: e.components.map((x) => this.expr(x)) } }];
    }
    if (e.nodeType === 'FunctionCall') {
      const head = callable(e), def = this.ctx.byId.get(head.referencedDeclaration);
      if (head.memberName === 'decode' && type(head.expression) === 'abi') {
        this.event('abi_decode_required', e);
        if (e.arguments.every(pureExpr)) {
          const data = this.expr(e.arguments[0]), tuple = e.arguments[1];
          const fields = tuple.components || [tuple];
          if (data?.kind === 'sequence' && fields.length && fields.every((f) =>
            f?.nodeType === 'ElementaryTypeNameExpression' && /^(?:bool|address|u?int\d*|bytes\d+)$/.test(f.typeName?.name))) {
            const length = this.field(data, 'length', 'uint');
            s.terms.push('(' + length.code + ' >= uint256(' + (32 * fields.length) + '))');
            this.event('abi_minimum_bytes', e, String(32 * fields.length));
          }
          // The bytes themselves and canonical encoding remain runtime conditions.
          return [{ s, value: null }];
        }
      }
      if (head.nodeType === 'Identifier' && head.typeDescriptions?.typeIdentifier?.startsWith('t_function_internal') &&
          def?.body && !def.virtual && !def.modifiers?.length && !e.names?.length &&
          def.parameters.parameters.length === e.arguments.length && e.arguments.every((a) => pureExpr(a) || this.replacements.has(a)) &&
          !this.helpers.includes(def.id) && this.helpers.length < this.budget.helper_depth) {
        const args = e.arguments.map((a) => this.expr(a)), local = { env: new Map(), terms: s.terms.slice(), returned: false };
        def.parameters.parameters.forEach((d, i) => this.bindDeclaration(local, d, args[i]));
        this.slots(def).forEach((d) => this.bindDeclaration(local, d, null));
        this.event('resolved_helper', e, def.name);
        this.helpers.push(def.id);
        const callerExpressions = this.replacements;
        // The next invocation can execute the same AST node again. Only the
        // caller's selected occurrence has the recorded return value.
        this.replacements = new Map();
        let outcomes;
        try { outcomes = this.statement(def.body, local); }
        finally { this.replacements = callerExpressions; this.helpers.pop(); }
        return outcomes.map((o) => {
          const parent = copy(s);
          this.env = parent.env;
          this.resetMemory();
          parent.terms = o.terms;
          const named = this.slots(def).map((d) => o.env.get(d.id));
          return { s: parent, value: o.explicitReturn ? o.value : named.length === 1 ? named[0] : { parts: named } };
        });
      }
    }
    if (this.indirectControl(e)) throw new Gap('opaque_evm_exit');
    this.event('abstract_expression', e);
    this.havoc(s, e);
    return [{ s, value: null }];
  }
  sequence(statements, states) {
    for (const n of statements) {
      states = states.flatMap((s) => s.returned ? [s] : this.statement(n, s));
      if (states.length > this.budget.alternatives) states = this.widen(n, states);
    }
    return states;
  }
  widen(n, states) {
    this.event('branch_join_weakened', n);
    return [false, true].flatMap((returned) => {
      const group = states.filter((s) => s.returned === returned);
      if (group.length < 2) return group;
      const env = new Map();
      for (const id of new Set(group.flatMap((s) => [...s.env.keys()]))) {
        const v = group[0].env.get(id);
        const identical = v?.code && group.every((s) => s.env.get(id)?.code === v.code);
        this.bindDeclaration({ env }, this.ctx.byId.get(id), identical ? v : null);
      }
      const terms = group[0].terms.filter((t) => group.every((s) => s.terms.includes(t)));
      return [{ env, terms, returned, explicitReturn: returned, value: null }];
    });
  }
  loopExits(n, s) {
    if (this.indirectControl(n)) throw new Gap('opaque_loop_evm_exit');
    this.event('loop_summary', n);
    this.havoc(s, n);
    // Include an arbitrary number of future iterations and either way to exit.
    // A possible early function return must not be forced through post-loop code.
    return [...walk(n)].some((x) => x.nodeType === 'Return')
      ? [s, { ...copy(s), returned: true, explicitReturn: true, value: null }] : [s];
  }
  statement(n, s) {
    if (++this.steps > this.budget.statements) throw new Gap('statement_budget');
    if (!n) return [s];
    if (block(n)) return this.sequence(n.statements, [s]);
    if (n.nodeType === 'IfStatement') {
      return this.evaluate(n.condition, s).flatMap(({ s: base, value }) =>
        [true, false].flatMap((positive) => {
          const branch = copy(base);
          this.replacements.set(n.condition, value);
          const passes = this.property(n.condition, branch, positive);
          this.replacements.delete(n.condition);
          return passes ? this.statement(positive ? n.trueBody : n.falseBody, branch) : [];
        }));
    }
    if (['RevertStatement', 'Throw'].includes(n.nodeType) ||
        (n.nodeType === 'ExpressionStatement' && built(n.expression, ['revert']))) {
      this.event('revert', n); return [];
    }
    if (n.nodeType === 'Return') return this.evaluate(n.expression, s).map(({ s, value }) =>
      ({ ...s, returned: true, explicitReturn: Boolean(n.expression), value }));
    if (n.nodeType === 'ExpressionStatement') {
      const e = n.expression;
      if (built(e, ['require', 'assert'])) {
        if (e.arguments.slice(1).some((a) => !pureExpr(a))) throw new Gap('impure_guard_arguments');
        return this.evaluate(e.arguments[0], s).flatMap(({ s: base, value }) => {
          this.replacements.set(e.arguments[0], value);
          const pass = this.property(e.arguments[0], base);
          this.replacements.delete(e.arguments[0]);
          return pass ? [base] : [];
        });
      }
      if (e.nodeType === 'Assignment' && e.operator === '=' && ['Identifier', 'TupleExpression'].includes(e.leftHandSide.nodeType)) {
        return this.evaluate(e.rightHandSide, s).map(({ s: out, value }) => {
          const left = e.leftHandSide;
          const dests = left.nodeType === 'TupleExpression' ? left.components : [left];
          dests.forEach((d, i) => {
            if (d?.nodeType === 'Identifier' && out.env.has(d.referencedDeclaration))
              this.bindDeclaration(out, this.ctx.byId.get(d.referencedDeclaration), value?.parts ? value.parts[i] : dests.length === 1 ? value : null);
            else if (d) this.havoc(out, e);
          });
          return out;
        });
      }
      return this.evaluate(e, s).map((o) => o.s);
    }
    if (n.nodeType === 'VariableDeclarationStatement') {
      return this.evaluate(n.initialValue, s).map(({ s: out, value }) => {
        n.declarations.forEach((d, i) => this.bindDeclaration(out, d, value?.parts ? value.parts[i] : n.declarations.length === 1 ? value : null));
        return out;
      });
    }
    if (n.nodeType === 'InlineAssembly') {
      const isCall = (x, names) => x?.nodeType === 'YulFunctionCall' && names.includes(x.functionName.name);
      // Only a straight-line assembly block ending in an unconditional abort is terminal.
      const straight = n.AST?.statements || [];
      if (straight.length && straight.every((x) => ['YulVariableDeclaration', 'YulAssignment', 'YulExpressionStatement'].includes(x.nodeType)) &&
          !this.indirectControl(n) && isCall(straight.at(-1).expression, ['revert', 'invalid'])) {
        this.event('assembly_abort', n); return [];
      }
    }
    if (loop(n)) return this.loopExits(n, s);
    if (n.nodeType === 'TryStatement') {
      if (this.indirectControl(n.externalCall)) throw new Gap('opaque_try_arguments');
      this.event('try_outcomes_abstracted', n.externalCall);
      this.havoc(s, n.externalCall);
      return n.clauses.flatMap((clause) => {
        const branch = copy(s);
        (clause.parameters?.parameters || []).forEach((d) => this.bindDeclaration(branch, d, null));
        return this.statement(clause.block, branch);
      });
    }
    if (this.indirectControl(n)) throw new Gap('opaque_control_flow');
    this.havoc(s, n);
    return [s];
  }

  // Continue from this occurrence only. A successful child of a try returns
  // into its success clause. A catch that returns normally is a different path.
  after(root, site, states) {
    const trail = ancestry(root, site);
    if (!trail) throw new Gap('unmapped_continuation');
    const enclosingLoop = trail.findIndex(loop);
    if (enclosingLoop >= 0) states = states.flatMap((s) => this.loopExits(trail[enclosingLoop], s));
    for (let i = enclosingLoop >= 0 ? enclosingLoop - 1 : trail.length - 2; i >= 0; i--) {
      const p = trail[i], child = trail[i + 1];
      if (block(p)) {
        const at = p.statements.indexOf(child);
        if (at < 0) throw new Gap('unmapped_block_continuation');
        states = this.sequence(p.statements.slice(at + 1), states);
      } else if (p.nodeType === 'TryStatement' && child === p.externalCall) {
        if (child !== site || p.clauses[0]?.errorName !== '') throw new Gap('unresolved_try_result');
        const clause = p.clauses[0], val = this.replacements.get(site);
        this.event('selected_try_success', p.externalCall);
        for (const s of states)
          (clause.parameters?.parameters || []).forEach((d, j, ds) =>
            this.bindDeclaration(s, d, val?.parts ? val.parts[j] : ds.length === 1 ? val : null));
        states = this.sequence([clause.block], states);
      } else if (['VariableDeclarationStatement', 'ExpressionStatement', 'Return', 'RevertStatement', 'EmitStatement'].includes(p.nodeType) ||
               (p.nodeType === 'IfStatement' && child === p.condition)) {
        states = this.sequence([p], states);
      } else if (p.nodeType.endsWith('Statement') && !['TryStatement', 'IfStatement'].includes(p.nodeType)) {
        throw new Gap('unmapped_statement_continuation');
      }
    }
    return states;
  }
  before(n) {
    if (n && (['Return', 'Throw', 'RevertStatement'].includes(n.nodeType) ||
      (n.nodeType === 'ExpressionStatement' && built(n.expression, ['revert'])))) {
      this.guards.push({ at: this.ctx.ref(n), frame: this.index, stage: this.stage, term: 'false',
        expression: this.ctx.literal(n), positive: true });
      return;
    }
    const e = n?.expression;
    if (this.stage === 'modifier_before' && n?.nodeType === 'ExpressionStatement' && e.nodeType === 'FunctionCall' &&
      callable(e).typeDescriptions?.typeIdentifier?.startsWith('t_function_internal')) {
      const env = this.env;
      const outcomes = this.evaluate(e, { env: structuredClone(env), terms: [], returned: false });
      this.env = env;
      const term = disjunction(outcomes.map(({ s }) => conjunction(s.terms)));
      if (term !== 'true') this.guards.push({ at: this.ctx.ref(e), frame: this.index, stage: this.stage,
        expression: this.ctx.literal(e), positive: true, term });
      this.effects(e);
      return;
    }
    super.before(n);
  }
  prepare(spots) {
    let actual = [], sender;
    return spots.map((spot, i) => {
      const { func, ctx, site } = spot;
      this.index = i;
      this.ctx = ctx;
      const internal = i > 0 && !spots[i - 1].frame.dispatch &&
        callable(spots[i - 1].site).typeDescriptions?.typeIdentifier?.startsWith('t_function_internal');
      if (!internal) sender = this.fresh('address');
      this.sender = sender;
      this.frames.push({ arguments: [], modifiers: [], return_checked: false });
      this.env = new Map();
      func.parameters.parameters.forEach((d, j) => this.bindDeclaration({ env: this.env }, d, actual[j]));
      this.slots(func).forEach((d) => this.bindDeclaration({ env: this.env }, d, null));
      const mods = [];
      for (const invocation of func.modifiers || []) {
        const def = ctx.byId.get(invocation.modifierName?.referencedDeclaration);
        if (!def?.body || def.nodeType !== 'ModifierDefinition' || def.virtual) throw new Gap('unresolved_modifier');
        const placeholders = [...walk(def.body)].filter((n) => n.nodeType === 'PlaceholderStatement');
        if (placeholders.length !== 1) throw new Gap('modifier_placeholder_count');
        const marker = placeholders[0];
        if (ancestry(def.body, marker).some(loop)) throw new Gap('repeated_modifier_placeholder');
        const args = invocation.arguments || [];
        if (args.length !== def.parameters.parameters.length) throw new Gap('modifier_argument_count');
        const simple = args.every(pureExpr);
        if (!simple) this.effects(invocation);
        def.parameters.parameters.forEach((d, j) => this.bindDeclaration({ env: this.env }, d, simple ? this.expr(args[j]) : null));
        this.stage = 'modifier_before';
        this.frames.at(-1).modifiers.push({ name: def.name, invocation: ctx.ref(invocation), definition: ctx.ref(def) });
        this.site = marker;
        this.descend(def.body, span(marker)[0]);
        mods.push({ def, marker });
      }
      this.stage = 'prefix';
      this.site = site;
      this.descend(func.body, spot.pos);
      if (i + 1 < spots.length) actual = this.bind(spot, spots[i + 1]);
      return { spot, sender, mods, env: new Map(this.env) };
    });
  }
  finish({ spot, sender, mods, env }, result) {
    this.ctx = spot.ctx;
    this.sender = sender;
    this.stage = 'body_after';
    this.env = new Map(env);
    this.effects(spot.site);
    this.replacements = new Map([[spot.site, result]]);
    let states = this.after(spot.func.body, spot.site, [{ env: this.env, terms: [], returned: false }]);
    const slots = this.slots(spot.func);
    for (const s of states) {
      if (s.explicitReturn)
        slots.forEach((d, i) => this.bindDeclaration(s, d, s.value?.parts ? s.value.parts[i] : slots.length === 1 ? s.value : null));
    }
    this.stage = 'modifier_after';
    for (const { def, marker } of mods.slice().reverse()) {
      // A Solidity return exits the body (or current modifier), then resumes
      // at the enclosing placeholder. The saved return slots stay in scope.
      for (const s of states) { s.returned = false; s.value = null; }
      states = this.after(def.body, marker, states);
    }
    const outputs = slots.map((d) => this.fresh(kind(d)));
    const terms = states.map((s) => {
      const conditions = s.terms.slice();
      slots.forEach((d, i) => {
        const v = s.env.get(d.id), output = outputs[i];
        if (v?.code && output?.code && v.kind === output.kind) conditions.push('(' + output.code + ' == ' + v.code + ')');
      });
      return conjunction(conditions);
    });
    this.summaries.push(disjunction(terms));
    this.frames[this.index].return_checked = true;
    return outputs.length === 1 ? outputs[0] : { parts: outputs };
  }
  path(spots) {
    let gap = null, exits = [], prefixReady = false;
    try {
      const frames = this.prepare(spots);
      prefixReady = true;
      const ok = this.fresh('bool'), last = spots.at(-1);
      if (!callable(last.site).typeDescriptions?.typeIdentifier?.startsWith('t_function_barecall_'))
        throw new Gap('unresolved_low_level_success');
      this.index = spots.length - 1;
      this.stage = 'terminal';
      this.event('required_evm_success', last.site);
      let result = type(last.site).startsWith('tuple(') ? { parts: [ok, null] } : ok;
      for (let i = frames.length - 1; i >= 0; i--) {
        this.index = i;
        result = this.finish(frames[i], result);
      }
      exits = [ok.code, ...this.summaries];
    } catch (e) {
      if (!(e instanceof Gap) && !/^(unmapped|unresolved)_/.test(e.message)) throw e;
      gap = e.message;
      // An unmodeled successful exit can bypass other internal frames. Discard
      // ALL suffix constraints, even summaries already produced for inner frames.
    }
    const guards = prefixReady ? this.guards : [];
    const terms = [...new Set([...guards.map((g) => g.term), ...exits])].filter((t) => t !== 'true');
    const used = new Set(terms.flatMap((t) => t.match(/\bv\d+\b/g) || []));
    return { terms, symbols: this.symbols.filter((s) => used.has(s.name)), gap, guards, events: [...this.events.values()],
      frames: this.frames, complete: !gap, weakened: [...this.weakened].sort() };
  }
}

module.exports = { Completion };
