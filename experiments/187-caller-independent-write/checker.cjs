'use strict';

// Interpret a closed scalar Solidity fragment. Any missing semantics invalidates the
// whole relation, including an unsupported operation after its selected write.
const { walk } = require('../73-smt-path-feasibility/ast.cjs');
const { Gap, Terms, word, literal, bool } = require('./terms.cjs');

function width(node) {
  const type = node.typeDescriptions?.typeString;
  if (type === 'bool') return 'bool';
  if (/^address( payable)?$/.test(type) || /^contract /.test(type)) return 160;
  if (/^uint(\d+)?$/.test(type)) return Number(type.slice(4) || 256);
  throw new Gap('unsupported scalar type: ' + type);
}
function zero(node) {
  return width(node) === 'bool' ? bool(false) : literal(0);
}

class Projection {
  constructor(unit, host, field, write, writer) {
    this.u = unit;
    this.t = new Terms();
    this.nodes = new Map([...walk(unit.tree)].map((n) => [n.id, n]));
    this.chain = host.linearizedBaseContracts.map((id) => this.nodes.get(id));
    this.field = field;
    this.write = write;
    this.writer = writer;
    this.storage = new Map();
    this.before = new Map();
    this.stack = [];
    this.guards = [];
    this.hit = bool(false);
    this.sites = new Set();
    this.sender = this.t.input('caller', 160, true);
  }
  fail(n, why) {
    throw new Gap(why + ' at line ' + this.u.lineAt(n));
  }
  initial(decl) {
    if (!this.before.has(decl.id))
      this.before.set(decl.id, this.t.input('s' + decl.id, width(decl)));
    return this.before.get(decl.id);
  }
  read(decl, frame) {
    if (!decl || decl.nodeType !== 'VariableDeclaration') throw new Gap('unresolved variable');
    if (decl.constant || decl.mutability === 'immutable')
      this.fail(decl, 'constant/immutable read unsupported');
    if (decl.stateVariable) return this.storage.get(decl.id) || this.initial(decl);
    if (!frame.has(decl.id)) this.fail(decl, 'unbound local');
    return frame.get(decl.id);
  }
  assign(decl, value, frame, path) {
    const prior = this.read(decl, frame);
    (decl.stateVariable ? this.storage : frame).set(decl.id, this.t.ite(path, value, prior));
  }
  resolve(ref) {
    const base = this.nodes.get(ref.referencedDeclaration);
    if (!base) this.fail(ref, 'unresolved call');
    // A statically qualified library call is bound to its declaration. For virtual
    // members, select the most derived override by compiler declaration IDs.
    if (!base.virtual) return base;
    const family = new Set([base.id]);
    for (const c of [...this.chain].reverse())
      for (const d of c.nodes)
        if ([...(d.baseFunctions || []), ...(d.baseModifiers || [])].some((id) => family.has(id)))
          family.add(d.id);
    for (const c of this.chain) {
      const found = c.nodes.find((d) => family.has(d.id));
      if (found) return found;
    }
    this.fail(ref, 'unresolved virtual dispatch');
  }
  expression(n, frame, path) {
    const E = (x) => this.expression(x, frame, path);
    switch (n.nodeType) {
      case 'Literal': {
        if (n.kind === 'bool') return bool(n.value === 'true');
        const m = /^int_const (\d+)$/.exec(n.typeDescriptions.typeString);
        if (m && BigInt(m[1]) < 1n << 256n) return literal(m[1]);
        break;
      }
      case 'Identifier':
        return this.read(this.nodes.get(n.referencedDeclaration), frame);
      case 'MemberAccess':
        if (
          n.expression.typeDescriptions.typeIdentifier === 't_magic_message' &&
          n.memberName === 'sender'
        )
          return this.sender;
        break;
      case 'UnaryOperation':
        if (n.operator === '!') return this.t.neg(E(n.subExpression));
        break;
      case 'BinaryOperation': {
        const ops = {
          '==': '=',
          '!=': 'distinct',
          '>': 'bvugt',
          '<': 'bvult',
          '>=': 'bvuge',
          '<=': 'bvule',
          '||': 'or',
          '&&': 'and',
        };
        if (!ops[n.operator]) break;
        const a = E(n.leftExpression);
        const rightPath =
          n.operator === '&&'
            ? this.t.and(path, a)
            : n.operator === '||'
              ? this.t.and(path, this.t.neg(a))
              : path;
        const b = this.expression(n.rightExpression, frame, rightPath);
        return this.t.op(ops[n.operator], 'Bool', a, b);
      }
      case 'FunctionCall':
        if (n.kind === 'typeConversion' && n.arguments.length === 1) {
          const bits = width(n),
            a = E(n.arguments[0]);
          if (bits === 'bool' || a.sort !== word) break;
          return bits === 256 ? a : this.t.op('bvand', word, a, literal((1n << BigInt(bits)) - 1n));
        }
        return this.call(n, frame, path, true);
    }
    this.fail(n, 'unsupported expression ' + n.nodeType);
  }
  call(n, frame, path, needsResult) {
    const ref = n.expression,
      id = ref.typeDescriptions.typeIdentifier;
    if (n.names?.length) this.fail(n, 'named argument order unsupported');
    if (id.startsWith('t_function_revert_') && !this.nodes.has(ref.referencedDeclaration)) {
      if (needsResult || n.arguments.some((a) => a.kind !== 'string'))
        this.fail(n, 'unsupported revert arguments');
      this.guard(n, path, bool(false));
      return;
    }
    if (
      id.startsWith('t_function_require_') &&
      ref.referencedDeclaration > 0 &&
      !this.nodes.has(ref.referencedDeclaration)
    ) {
      if (
        needsResult ||
        n.arguments.length > 2 ||
        (n.arguments[1] && n.arguments[1].kind !== 'string')
      )
        this.fail(n, 'unsupported require overload');
      this.guard(n, path, this.expression(n.arguments[0], frame, path));
      return;
    }
    if (!id.startsWith('t_function_internal_')) this.fail(n, 'non-internal call');
    if (ref.nodeType !== 'Identifier') {
      const scope = this.nodes.get(ref.expression?.referencedDeclaration);
      if (ref.nodeType !== 'MemberAccess' || scope?.contractKind !== 'library')
        this.fail(n, 'unhandled dispatch');
    }
    const target = this.resolve(ref);
    if (needsResult && !['pure', 'view'].includes(target.stateMutability))
      this.fail(n, 'effectful nested expression');
    const args = n.arguments.map((x) => this.expression(x, frame, path));
    return this.invoke(target, args, path, needsResult);
  }
  guard(node, path, condition) {
    const term = this.t.implies(path, condition);
    this.guards.push({ line: this.u.lineAt(node), term });
  }
  invoke(fn, args, path, needsResult) {
    if (!fn.body || this.stack.includes(fn.id) || this.stack.length > 32)
      this.fail(fn, 'missing body or recursive call');
    if (
      fn.parameters.parameters.length !== args.length ||
      !!fn.returnParameters.parameters.length !== needsResult
    )
      this.fail(fn, 'unsupported call arity');
    if (
      needsResult &&
      (fn.modifiers.length ||
        fn.returnParameters.parameters.length !== 1 ||
        fn.body.statements.at(-1)?.nodeType !== 'Return')
    )
      this.fail(fn, 'unsupported return structure');
    this.stack.push(fn.id);
    const frame = new Map(fn.parameters.parameters.map((p, i) => [p.id, args[i]]));
    let result;
    const layer = (i, predicate) => {
      if (i === fn.modifiers.length) {
        for (const s of fn.body.statements) {
          if (s.nodeType === 'Return' && needsResult && s === fn.body.statements.at(-1))
            result = this.expression(s.expression, frame, predicate);
          else this.statement(s, frame, predicate, null);
        }
        return;
      }
      const m = fn.modifiers[i],
        mod = this.resolve(m.modifierName);
      if (
        !mod.body ||
        mod.nodeType !== 'ModifierDefinition' ||
        mod.parameters.parameters.length ||
        m.arguments?.length ||
        !/^[A-Za-z_$][\w$]*$/.test(m.modifierName.name) ||
        [...walk(mod.body)].filter((n) => n.nodeType === 'PlaceholderStatement').length > 1
      )
        this.fail(m, 'unsupported modifier');
      this.statement(mod.body, new Map(), predicate, (p) => layer(i + 1, p));
    };
    layer(0, path);
    this.stack.pop();
    return result;
  }
  statement(n, frame, path, placeholder) {
    switch (n.nodeType) {
      case 'Block':
        for (const s of n.statements) this.statement(s, frame, path, placeholder);
        return;
      case 'PlaceholderStatement':
        if (!placeholder) break;
        placeholder(path);
        return;
      case 'IfStatement': {
        const c = this.expression(n.condition, frame, path);
        this.statement(n.trueBody, frame, this.t.and(path, c), placeholder);
        if (n.falseBody)
          this.statement(n.falseBody, frame, this.t.and(path, this.t.neg(c)), placeholder);
        return;
      }
      case 'VariableDeclarationStatement': {
        const [d] = n.declarations;
        if (!d || n.declarations.length !== 1) break;
        frame.set(d.id, n.initialValue ? this.expression(n.initialValue, frame, path) : zero(d));
        return;
      }
      case 'ExpressionStatement': {
        const e = n.expression;
        if (e.nodeType === 'FunctionCall') {
          this.call(e, frame, path, false);
          return;
        }
        if (
          e.nodeType !== 'Assignment' ||
          e.operator !== '=' ||
          e.leftHandSide.nodeType !== 'Identifier'
        )
          break;
        const d = this.nodes.get(e.leftHandSide.referencedDeclaration);
        this.assign(d, this.expression(e.rightHandSide, frame, path), frame, path);
        const f = this.nodes.get(this.stack.at(-1));
        if (d.id === this.field.id && this.u.lineAt(e) === this.write && f.name === this.writer) {
          this.sites.add(e.id);
          this.hit = this.t.op('or', 'Bool', this.hit, path);
        }
        return;
      }
      case 'EmitStatement':
        if (
          this.nodes.get(n.eventCall.expression.referencedDeclaration)?.nodeType !==
          'EventDefinition'
        )
          break;
        for (const a of n.eventCall.arguments) this.expression(a, frame, path);
        return;
      case 'RevertStatement':
        if (
          this.nodes.get(n.errorCall?.expression?.referencedDeclaration)?.nodeType !==
          'ErrorDefinition'
        )
          break;
        for (const a of n.errorCall.arguments) this.expression(a, frame, path);
        this.guard(n, path, bool(false));
        return;
      case 'InlineAssembly': {
        const stmts = n.AST?.statements,
          a = stmts?.[0],
          call = a?.value;
        if (
          stmts?.length !== 1 ||
          a.nodeType !== 'YulAssignment' ||
          a.variableNames.length !== 1 ||
          call?.nodeType !== 'YulFunctionCall' ||
          call.functionName.name !== 'extcodesize' ||
          call.arguments.length !== 1 ||
          call.arguments[0].nodeType !== 'YulIdentifier'
        )
          break;
        const refs = n.externalReferences || [];
        const decl = (y) =>
          this.nodes.get(
            refs.find((r) => r.src === y.src && !r.isSlot && !r.isOffset)?.declaration,
          );
        const dst = decl(a.variableNames[0]),
          src = decl(call.arguments[0]);
        if (
          !dst ||
          !src ||
          dst.stateVariable ||
          src.stateVariable ||
          width(dst) !== 256 ||
          width(src) !== 160
        )
          break;
        this.t.uf = true;
        this.assign(dst, this.t.op('codeSize', word, this.read(src, frame)), frame, path);
        return;
      }
    }
    this.fail(n, 'unsupported statement ' + n.nodeType);
  }
}

function evaluate(unit, host, entry, relation) {
  try {
    if (
      !unit.tree ||
      !host ||
      !entry ||
      entry.kind !== 'function' ||
      !['external', 'public'].includes(entry.visibility)
    )
      throw new Gap('missing typed external entry');
    const declarations = [...walk(unit.tree)].filter(
      (d) =>
        d.stateVariable &&
        d.name === relation.field &&
        unit.lineAt(d) === relation.declaration[1] &&
        relation.declaration[0] === unit.sha,
    );
    const sourceIndex = /^p(\d+)$/.exec(relation.origin);
    if (declarations.length !== 1 || !sourceIndex)
      throw new Gap('ambiguous slot or input parameter');
    const field = declarations[0],
      vm = new Projection(unit, host, field, relation.write, relation.writer);
    // Resolve the outer ABI selector on the concrete instance before examining an
    // inherited body. Using a shadowed implementation would prove the wrong entry.
    const dispatch =
      entry.functionSelector &&
      vm.chain
        .flatMap((c) => c.nodes)
        .find(
          (d) =>
            d.functionSelector === entry.functionSelector &&
            ['public', 'external'].includes(d.visibility),
        );
    if (dispatch?.id !== entry.id) throw new Gap('unverified external entry dispatch');
    if (!vm.chain.some((c) => c.nodes.some((d) => d.id === field.id)))
      throw new Gap('foreign storage host');
    if (width(field) !== 160) throw new Gap('not a scalar address slot');
    const args = entry.parameters.parameters.map((p, i) => vm.t.input('arg' + i, width(p)));
    const index = Number(sourceIndex[1]);
    if (!args[index] || width(entry.parameters.parameters[index]) !== 160)
      throw new Gap('not a scalar address argument');
    vm.invoke(entry, args, bool(true), false);
    if (vm.sites.size !== 1) throw new Gap('selected source write not uniquely visited');
    const t = vm.t,
      old = vm.initial(field);
    // Only obligations whose data AND control do not depend on caller enter the
    // domain. Caller-sensitive checks always stay in the property being proved.
    const domain = t.and(...vm.guards.filter((g) => !g.term.caller).map((g) => g.term));
    const completes = t.and(...vm.guards.map((g) => g.term));
    const value = vm.storage.get(field.id);
    const committed = t.and(completes, vm.hit, t.eq(value, args[index]));
    const change = t.neg(t.eq(old, args[index]));
    const queries = {
      changed_write_possible: t.check(t.and(domain, change, committed)),
      caller_counterexample: t.check(t.and(domain, t.neg(committed))),
    };
    const cleared = [...vm.before].map(([id, term]) => t.eq(term, zero(vm.nodes.get(id))));
    queries.fresh_storage_changed_write_possible = t.check(
      t.and(domain, ...cleared, change, committed),
    );
    const existence = queries.changed_write_possible.result,
      counterexample = queries.caller_counterexample.result;
    let status = 'unknown';
    if (existence === 'sat' && counterexample === 'unsat') status = 'proved';
    if (existence === 'unsat' || counterexample === 'sat') status = 'not_proved';
    return {
      status,
      queries,
      condition_lines: [
        ...new Set(vm.guards.filter((g) => !g.term.caller).map((g) => g.line)),
      ].sort((a, b) => a - b),
      caller_dependent_check_lines: [
        ...new Set(vm.guards.filter((g) => g.term.caller).map((g) => g.line)),
      ].sort((a, b) => a - b),
      property_checked:
        'For every fixed source state, world and ABI arguments satisfying the caller-independent source guards, every caller visits this write, returns normally and leaves the selected slot equal to the designated argument. A possible changed write is checked independently. Assumes adequate gas, valid ABI invocation and zero call value.',
    };
  } catch (err) {
    if (!(err instanceof Gap)) throw err;
    return { status: 'unknown', reason: err.message };
  }
}
module.exports = { evaluate };
