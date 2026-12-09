'use strict';
const {callable, walk} = require('../73-smt-path-feasibility/ast.cjs');
const {index, type, signature, formals, outputs, children, unique, expression, reduceValue, valKey,
  callSemantics, assemblyIntent} = require('./model.cjs');

const DEFAULT_LIMITS = Object.freeze({maxDepth: 8, maxFrames: 220, maxSteps: 9000, maxBranches: 250});
const typeOf = (node) => node?.typeDescriptions?.typeIdentifier || '';
const copy = (s) => ({...s, env: new Map(s.env), guards: [...s.guards]});
const flow = (normal, exits = []) => ({normal, exits});
const literal = (text) => expression('literal', text);
const zero = literal('0');
const argsText = (args) => args.map((arg) => arg?.text || '?').join(', ');
const unwrap = (node) => node?.nodeType === 'TupleExpression' && node.components.length === 1
  ? unwrap(node.components[0]) : node;

class Engine {
  constructor(units, options) {
    this.model = index(units);
    this.limits = Object.fromEntries(Object.entries(DEFAULT_LIMITS)
      .map(([name, defaultValue]) => [name, options[name] ?? defaultValue]));
    for (const [name, minimum] of Object.entries({maxDepth: 0, maxFrames: 1, maxSteps: 1, maxBranches: 1})) {
      if (!Number.isInteger(this.limits[name]) || this.limits[name] < minimum)
        throw Error('Invalid bound ' + name);
    }
    this.frames = [];
    this.conditions = [];
    this.effects = [];
    this.unresolved = [];
    this.used = {maxDepth: 0, frames: 0, steps: 0, branches: 0};
    this.truncated = false;
    this.limitSites = new Set();
  }

  extract(target) {
    const {contracts, source, bases, owners, evidence} = this.model;
    const hosts = contracts.filter((c) => c.name === target.contract &&
      (!target.source_sha256 || source(c)?.sha === target.source_sha256));
    if (hosts.length !== 1) throw Error('Expected one compiled target contract ' + target.contract);
    const host = hosts[0], methods = new Map();
    for (const contract of bases(host)) {
      for (const node of contract.nodes) {
        if (node.nodeType !== 'FunctionDefinition' || node.name !== target.function ||
            !['public', 'external'].includes(node.visibility) ||
            node.isConstructor || node.kind === 'constructor') continue;
        if (!methods.has(signature(node))) methods.set(signature(node), node);
      }
    }
    const matches = [...methods.values()].filter((node) => node.body &&
      (!target.signature || signature(node) === target.signature) &&
      (!target.declaring_contract || owners.get(node.id)?.name === target.declaring_contract));
    if (matches.length !== 1) throw Error('Expected one implemented entry matching ' +
      host.name + '.' + (target.signature || target.function));
    const entry = matches[0];
    const parameters = formals(entry).map((parameter, position) => ({
      id: 'parameter:' + parameter.id, declaration_id: parameter.id, name: parameter.name,
      index: position, type: type(parameter), evidence: evidence(parameter),
    }));
    const args = parameters.map((parameter) => expression('entry_parameter', parameter.name || '(' + parameter.index + ')',
      [], {parameter_id: parameter.id, origins: [parameter.id]}));
    const execution = expression('entry_contract', 'address(this)', [],
      {contract: host.name, origins: ['execution:entry']});
    const sender = expression('entry_sender', 'msg.sender', [], {origins: ['sender:entry']});
    const value = expression('entry_value', 'msg.value', [], {origins: ['value:entry']});
    const state = {env: new Map(), guards: []};
    const frame = this.frame({kind: 'entry', decl: entry, host, execution, sender, value, args}, state);
    this.run(frame, state);
    this.deriveLedgerEffects();
    return {
      schema: 'function-semantics/v1',
      entry: {host: host.name, contract: owners.get(entry.id)?.name || null, signature: signature(entry),
        kind: entry.kind || 'function', visibility: entry.visibility, state_mutability: entry.stateMutability,
        declaration_id: entry.id, evidence: evidence(entry), frame: frame.id},
      parameters, frames: this.frames, effects: this.effects, conditions: this.conditions, unresolved: this.unresolved,
      bounds: {limits: this.limits, used: this.used, truncated: this.truncated},
    };
  }

  frame(properties, state) {
    const {kind, decl, host, callsite, parent, receiver, execution, sender, value, args = [], note} = properties;
    const id = 'frame:' + (++this.used.frames);
    const owner = this.model.owners.get(decl?.id);
    const path = [...(parent?.path || []), id];
    const candidate = ['external_candidate', 'library_delegatecall'].includes(kind) || Boolean(parent?.candidate);
    const depth = parent ? parent.depth + 1 : 0;
    const bindings = formals(decl).map((parameter, i) => ({
      declaration_id: parameter.id, parameter: parameter.name, type: type(parameter),
      evidence: this.model.evidence(parameter), value: reduceValue(args[i]),
    }));
    const row = {id, kind, parent: parent?.id || null, path, conditions: [...state.guards],
      declaration: decl ? {id: decl.id, contract: owner?.name || null, signature: signature(decl),
        evidence: this.model.evidence(decl)} : null,
      execution_contract: host?.name || null, receiver: reduceValue(receiver), sender: reduceValue(sender),
      execution_address: reduceValue(execution), msg_value: reduceValue(value),
      callsite: this.model.evidence(callsite), arguments: args.map(reduceValue), bindings,
      dispatch: note || (candidate ? 'conditional_compiled_body' : 'compiled_lexical_scope'),
    };
    this.frames.push(row);
    this.used.maxDepth = Math.max(this.used.maxDepth, depth);
    return {id, kind, decl, host, owner, path, candidate, execution, sender, value,
      depth, arguments: args, row, parent};
  }

  effect(frame, node, state, fields, confidence) {
    const row = {id: 'effect:' + (this.effects.length + 1), frame: frame.id, path: [...frame.path],
      conditions: [...state.guards], evidence: this.model.evidence(node), ...fields,
      confidence: confidence || (frame.candidate ? 'conditional_compiled_body' : 'source_observed'),
      implementation_scope: frame.candidate ? 'conditional_compiled_body' : 'entry_execution_scope'};
    this.effects.push(row);
    return row;
  }

  unknown(frame, node, state, reason, fields = {}, limit = false) {
    if (limit) {
      this.truncated = true;
      const key = [node?.src, frame.id, reason].join('|');
      if (this.limitSites.has(key)) return;
      this.limitSites.add(key);
    }
    this.unresolved.push({reason, frame: frame.id, path: [...frame.path], conditions: [...state.guards],
      evidence: this.model.evidence(node), ...fields});
  }

  allowFrame(parent, node, state) {
    const reason = parent.depth >= this.limits.maxDepth ? 'max_call_depth'
      : this.used.frames >= this.limits.maxFrames ? 'max_frames' : null;
    if (reason) this.unknown(parent, node, state, reason, {}, true);
    return !reason;
  }

  consume(name, frame, node, state) {
    const limit = name === 'steps' ? 'maxSteps' : 'maxBranches';
    if (this.used[name] < this.limits[limit]) {
      this.used[name]++;
      return true;
    }
    this.unknown(frame, node, state, 'max_' + name, {}, true);
    return false;
  }

  condition(frame, node, state, kind, predicate, holds, more = {}) {
    const id = 'condition:' + (this.conditions.length + 1);
    this.conditions.push({id, kind, frame: frame.id, path: [...frame.path],
      conditions: [...state.guards], evidence: this.model.evidence(node),
      predicate: reduceValue(predicate), holds, ...more});
    return id;
  }

  guarded(frame, node, state, kind, predicate, holds) {
    const child = copy(state);
    child.guards.push(this.condition(frame, node, state, kind, predicate, holds));
    return child;
  }

  join(frame, node, states) {
    const live = states.filter(Boolean);
    if (live.length < 2) return live[0] || null;
    const common = live[0].guards.filter((guard) => live.every((state) => state.guards.includes(guard)));
    const extras = live.map((state) => state.guards.filter((guard) => !common.includes(guard)));
    const siblings = extras.length === 2 && extras.every((path) => path.length === 1) &&
      extras.map(([id]) => this.conditions[Number(id.split(':')[1]) - 1]);
    const complementary = siblings && siblings[0].evidence?.start_byte === siblings[1].evidence?.start_byte &&
      siblings[0].frame === siblings[1].frame && siblings[0].kind === siblings[1].kind &&
      siblings[0].holds !== siblings[1].holds;
    const guards = [...common];
    if (!complementary && extras.every((part) => part.length)) {
      guards.push(this.condition(frame, node, {guards: common}, 'path_merge', null, true,
        {alternatives: extras}));
    }
    const env = new Map();
    const keys = unique(live.flatMap((state) => [...state.env.keys()]));
    for (const key of keys) {
      const values = live.map((item) => item.env.get(key) ||
        expression('unbound_local', this.model.declarations.get(key)?.name || '(unbound)'));
      env.set(key, this.choose(values, live.map((item) => item.guards)));
    }
    return {env, guards};
  }

  choose(values, paths) {
    if (values.every((value) => valKey(value) === valKey(values[0]))) return values[0];
    const parts = values[0]?.parts && values.every((value) => value?.parts?.length === values[0].parts.length)
      ? values[0].parts.map((_, i) => this.choose(values.map((value) => value.parts[i]), paths)) : undefined;
    return expression('path_choice', 'choice(' + argsText(values) + ')', values, {
      parts, alternatives: values.map((value, i) => ({conditions: paths[i], value})),
    });
  }

  run(frame, caller) {
    const initial = {env: new Map(), guards: [...caller.guards]};
    formals(frame.decl).forEach((param, i) => {
      if (frame.arguments[i]) initial.env.set(param.id, frame.arguments[i]);
    });
    for (const param of outputs(frame.decl)) {
      if (param.name) initial.env.set(param.id, expression('default_value', 'default(' + type(param) + ')'));
    }
    const result = this.withModifiers(frame, initial, 0);
    const completions = [...result.exits];
    if (result.normal) completions.push({state: result.normal, value: this.namedReturn(frame, result.normal)});
    const success = this.join(frame, frame.decl.body, completions.map((entry) => entry.state));
    const value = completions.length ? this.choose(completions.map((entry) => entry.value),
      completions.map((entry) => entry.state.guards)) : null;
    if (value) frame.row.return_value = reduceValue(value);
    return {success, value};
  }

  namedReturn(frame, state) {
    const vals = outputs(frame.decl).map((param) => state.env.get(param.id) ||
      expression('default_value', 'default(' + type(param) + ')'));
    if (vals.length < 2) return vals[0] || expression('no_value', '()');
    return expression('tuple', '(' + argsText(vals) + ')', vals, {parts: vals});
  }

  withModifiers(frame, state, position) {
    const use = frame.decl.modifiers?.[position];
    if (!use) return this.statement(frame.decl.body, frame, state);
    let modifier = this.model.declarations.get(use.modifierName?.referencedDeclaration);
    if (modifier?.virtual) {
      const sig = signature(modifier);
      modifier = this.model.bases(frame.host).flatMap((part) => part.nodes).find((part) =>
        part.nodeType === 'ModifierDefinition' && signature(part) === sig) || modifier;
    }
    if (!modifier?.body) {
      this.unknown(frame, use, state, 'modifier_body_unavailable');
      return flow(null);
    }
    if (!this.allowFrame(frame, use, state)) return flow(null);
    const args = this.arguments(use, modifier, frame, state);
    const modFrame = this.frame({kind: 'modifier', decl: modifier, host: frame.host, parent: frame,
      callsite: use, execution: frame.execution, sender: frame.sender, value: frame.value, args}, state);
    const modState = {env: new Map(formals(modifier).map((param, i) => [param.id, args[i]])), guards: [...state.guards]};
    const invocations = [];
    const placeholder = (resumeState) => {
      const inner = this.withModifiers(frame, {...copy(state), guards: [...resumeState.guards]}, position + 1);
      const completed = [...inner.exits];
      if (inner.normal) completed.push({state: inner.normal, value: this.namedReturn(frame, inner.normal)});
      invocations.push(...completed);
      const continuation = this.join(modFrame, use, completed.map((entry) => entry.state));
      return continuation ? {...resumeState, guards: continuation.guards} : null;
    };
    const result = this.statement(modifier.body, modFrame, modState, placeholder);
    if (!result.normal) return flow(null);
    if (!invocations.length) return flow({...state, guards: result.normal.guards});
    const inherited = new Set(invocations.flatMap((entry) => entry.state.guards));
    const post = result.normal.guards.filter((guard) => !inherited.has(guard));
    return flow(null, invocations.map((entry) => ({
      state: {...entry.state, guards: unique([...entry.state.guards, ...post])}, value: entry.value,
    })));
  }

  statements(rows, frame, state, placeholder) {
    let normal = state;
    const exits = [];
    for (const row of rows) {
      if (!normal) break;
      const next = this.statement(row, frame, normal, placeholder);
      exits.push(...next.exits);
      normal = next.normal;
    }
    return flow(normal, exits);
  }

  statement(node, frame, state, placeholder) {
    if (!node || !state) return flow(state);
    if (!this.consume('steps', frame, node, state)) return flow(null);
    switch (node.nodeType) {
      case 'Block':
      case 'UncheckedBlock':
        return this.statements(node.statements, frame, state, placeholder);
      case 'ExpressionStatement':
        this.evaluate(node.expression, frame, state);
        return flow(state.stopped ? null : state);
      case 'VariableDeclarationStatement': {
        const value = this.evaluate(node.initialValue, frame, state);
        for (const [i, local] of node.declarations.entries()) {
          if (!local) continue;
          if (local.storageLocation === 'storage') {
            const path = this.storagePath(node.initialValue, frame, state);
            if (path) state.env.set(local.id, expression('storage_alias', this.pathText(path), [], {storagePath: path}));
            else this.unknown(frame, node, state, 'storage_alias_unresolved');
          }
          if (!state.env.has(local.id)) state.env.set(local.id,
            (node.declarations.length === 1 ? value : value?.parts?.[i]) ||
            expression('unbound_local', local.name || '(tuple component)'));
        }
        return flow(state.stopped ? null : state);
      }
      case 'IfStatement': {
        const predicate = this.evaluate(node.condition, frame, state);
        if (state.stopped || !this.consume('branches', frame, node, state)) return flow(null);
        const yes = this.guarded(frame, node.condition, state, 'branch', predicate, true);
        const no = this.guarded(frame, node.condition, state, 'branch', predicate, false);
        const whenTrue = this.statement(node.trueBody, frame, yes, placeholder);
        const whenFalse = this.statement(node.falseBody, frame, no, placeholder);
        return flow(this.join(frame, node.condition, [whenTrue.normal, whenFalse.normal]),
          [...whenTrue.exits, ...whenFalse.exits]);
      }
      case 'Return': {
        const value = node.expression ? this.evaluate(node.expression, frame, state) : this.namedReturn(frame, state);
        return flow(null, state.stopped ? [] : [{state, value}]);
      }
      case 'RevertStatement':
        this.evaluate(node.errorCall, frame, state);
        return flow(null);
      case 'Throw':
        return flow(null);
      case 'EmitStatement': {
        const event = node.eventCall, head = callable(event);
        const args = event.arguments.map((arg) => this.evaluate(arg, frame, state));
        if (state.stopped) return flow(null);
        this.effect(frame, node, state, {kind: 'event', name: head.name || head.memberName,
          arguments: args.map(reduceValue)});
        return flow(state);
      }
      case 'PlaceholderStatement':
        return flow(placeholder ? placeholder(state) : state);
      case 'ForStatement':
      case 'WhileStatement':
      case 'DoWhileStatement':
        return this.loop(node, frame, state, placeholder);
      case 'TryStatement':
        return this.tryStatement(node, frame, state, placeholder);
      case 'InlineAssembly': {
        const intent = assemblyIntent(node, frame, this.model);
        if (intent) {
          const {call_node, ...fields} = intent;
          this.effect(frame, call_node, state, fields, 'wrapper_signature_and_yul_selector');
        }
        this.invalidateAssemblyLocals(node, state);
        this.unknown(frame, node, state, 'inline_assembly_not_fully_modeled');
        return flow(state);
      }
      case 'Break':
      case 'Continue':
        return flow(null);
      default:
        this.unknown(frame, node, state, 'statement_not_modeled', {node_type: node.nodeType});
        return flow(state);
    }
  }

  loop(node, frame, initial, placeholder) {
    const state = this.statement(node.initializationExpression, frame, initial, placeholder).normal;
    if (!state || !this.consume('branches', frame, node, state)) return flow(null);
    this.unknown(frame, node, state, 'loop_repetitions_unmodeled');
    const predicate = node.condition ? this.evaluate(node.condition, frame, state) : literal('true');
    const inside = node.nodeType === 'DoWhileStatement' ? copy(state)
      : this.guarded(frame, node.condition || node, state, 'bounded_loop_entry', predicate, true);
    const first = this.statement(node.body, frame, inside, placeholder);
    const completed = first.normal && node.loopExpression
      ? this.statement(node.loopExpression, frame, first.normal, placeholder).normal : first.normal;
    const continuation = copy(state);
    const assigned = new Set();
    for (const part of [...walk(node.body), ...walk(node.loopExpression)]) {
      const target = part.leftHandSide || (part.nodeType === 'UnaryOperation' ? part.subExpression : null);
      if (target) assigned.add(target.referencedDeclaration);
      if (part.nodeType === 'InlineAssembly')
        this.assemblyAssignments(part).forEach(({declaration}) => assigned.add(declaration));
    }
    for (const id of assigned) if (continuation.env.has(id))
      continuation.env.set(id, expression('unmodeled_loop_value',
        this.model.declarations.get(id)?.name || '(loop local)',
        [continuation.env.get(id), completed?.env.get(id), predicate]));
    return flow(continuation, first.exits);
  }

  assemblyAssignments(node) {
    const references = (node.externalReferences || []).flatMap((ref) =>
      ref.declaration !== undefined ? [ref] : Object.values(ref));
    if (!node.AST) return references.filter((ref) => !ref.isOffset && !ref.isSlot);
    const targets = new Set([...walk(node.AST)].filter((part) => part.nodeType === 'YulAssignment')
      .flatMap((part) => part.variableNames.map((name) => name.src)));
    return references.filter((ref) => targets.has(ref.src));
  }

  invalidateAssemblyLocals(node, state) {
    const references = (node.externalReferences || []).flatMap((ref) =>
      ref.declaration !== undefined ? [ref] : Object.values(ref));
    const inputs = references.map((ref) => state.env.get(ref.declaration)).filter(Boolean);
    for (const {declaration} of this.assemblyAssignments(node)) {
      const bound = state.env.get(declaration);
      if (!bound) continue;
      const name = this.model.declarations.get(declaration)?.name || bound.text;
      state.env.set(declaration, expression('unmodeled_assembly_value', name, inputs,
        {dependency_bound: 'conservative_assembly_references'}));
    }
  }

  tryStatement(node, frame, state, placeholder) {
    const value = this.evaluate(node.externalCall, frame, state, {caught: true});
    if (!this.consume('branches', frame, node, state)) return flow(null);
    const paths = [], exits = [];
    for (const [i, clause] of node.clauses.entries()) {
      const status = expression('try_outcome', i === 0 ? 'returns(' + value.text + ')' :
        'caught(' + (clause.errorName || 'any matching error') + ')', [value]);
      const candidate = this.guarded(frame, clause.block, state, i === 0 ? 'try_success' : 'try_catch', status, true);
      formals(clause).forEach((param, j) => candidate.env.set(param.id, i === 0
        ? value.parts?.[j] || value : expression('caught_error', param.name || '(error data)')));
      const result = this.statement(clause.block, frame, candidate, placeholder);
      paths.push(result.normal);
      exits.push(...result.exits);
    }
    return flow(this.join(frame, node.externalCall, paths), exits);
  }

  evaluate(node, frame, state, options = {}) {
    if (!node) return null;
    const raw = this.model.text(node);
    if (!options.silent && !this.consume('steps', frame, node, state)) {
      state.stopped = true;
      return expression('bounded_unknown', raw);
    }
    const evalChild = (child) => this.evaluate(child, frame, state, options);
    switch (node.nodeType) {
      case 'Identifier':
      case 'IdentifierPath': {
        if (node.name === 'this') return frame.execution;
        const id = node.referencedDeclaration;
        if (state.env.has(id)) return state.env.get(id);
        const decl = this.model.declarations.get(id);
        if (decl?.stateVariable) {
          const extra = {declaration_id: decl.id};
          if (decl.constant && decl.value) {
            extra.constant_expression = this.model.text(decl.value);
            extra.constant_evidence = this.model.evidence(decl.value);
          }
          return expression(decl.constant ? 'state_constant' : 'state_read', raw, [],
            {...extra, origins: ['state:' + decl.id]});
        }
        return expression('identifier', raw, [], Number.isInteger(id) && id >= 0 ? {declaration_id: id} : {});
      }
      case 'Literal':
        return literal(raw);
      case 'MemberAccess': {
        if (node.expression.name === 'msg' && node.memberName === 'sender') return frame.sender;
        if (node.expression.name === 'msg' && node.memberName === 'value') return frame.value;
        const obj = evalChild(node.expression);
        if (obj.fields?.has(node.referencedDeclaration)) return obj.fields.get(node.referencedDeclaration);
        const id = node.referencedDeclaration;
        const decl = this.model.declarations.get(id);
        if (decl?.stateVariable && decl.constant && decl.value) {
          return expression('state_constant', obj.text + '.' + node.memberName, [obj],
            {declaration_id: id, constant_expression: this.model.text(decl.value),
              constant_evidence: this.model.evidence(decl.value), origins: ['state:' + id, ...obj.origins]});
        }
        return expression('member', obj.text + '.' + node.memberName, [obj]);
      }
      case 'IndexAccess': {
        const base = evalChild(node.baseExpression), key = evalChild(node.indexExpression);
        return expression('index', base.text + '[' + (key?.text || '') + ']', [base, key],
          {declaration_id: base.declaration_id});
      }
      case 'IndexRangeAccess': {
        const base = evalChild(node.baseExpression), start = evalChild(node.startExpression), end = evalChild(node.endExpression);
        return expression('slice', base.text + '[' + (start?.text || '') + ':' + (end?.text || '') + ']', [base, start, end]);
      }
      case 'BinaryOperation': {
        const lhs = evalChild(node.leftExpression);
        let rhs;
        if (!options.silent && ['&&', '||'].includes(node.operator) &&
            [...walk(node.rightExpression)].some((part) =>
              ['FunctionCall', 'Assignment'].includes(part.nodeType) ||
              ['++', '--', 'delete'].includes(part.operator))) {
          if (!this.consume('branches', frame, node, state)) return expression('bounded_unknown', raw, [lhs]);
          const and = node.operator === '&&';
          const active = this.guarded(frame, node.leftExpression, state, 'short_circuit', lhs, and);
          const skipped = this.guarded(frame, node.leftExpression, state, 'short_circuit', lhs, !and);
          rhs = this.evaluate(node.rightExpression, frame, active, options);
          const merged = this.join(frame, node, [active.stopped ? null : active, skipped]);
          state.env = merged.env;
          state.guards = merged.guards;
        } else rhs = evalChild(node.rightExpression);
        const summarize = (operand) => ({kind: operand.kind, text: operand.text, origins: operand.origins,
          external_frame: operand.external_frame, return_frame: operand.return_frame});
        return expression('binary', '(' + lhs.text + ' ' + node.operator + ' ' + rhs.text + ')', [lhs, rhs],
          {operator: node.operator, operands: [summarize(lhs), summarize(rhs)]});
      }
      case 'UnaryOperation': {
        const value = evalChild(node.subExpression);
        if (!options.silent && ['++', '--', 'delete'].includes(node.operator)) {
          const next = node.operator === 'delete' ? expression('default_value', 'default(' + type(node.subExpression) + ')')
            : expression('binary', '(' + value.text + (node.operator === '++' ? ' + 1)' : ' - 1)'), [value]);
          this.write(node.subExpression, node, frame, state, next, node.operator,
            node.operator === 'delete' ? null : literal('1'));
          return node.prefix ? next : value;
        }
        return expression('unary', node.prefix ? node.operator + value.text : value.text + node.operator, [value]);
      }
      case 'TupleExpression': {
        const vals = node.components.map(evalChild);
        if (vals.length === 1 && vals[0] && !node.isInlineArray) return vals[0];
        const marks = node.isInlineArray ? ['[', ']'] : ['(', ')'];
        return expression('tuple', marks[0] + argsText(vals) + marks[1], vals, {parts: vals});
      }
      case 'Conditional': {
        const predicate = evalChild(node.condition);
        if (options.silent) return expression('opaque_conditional', raw, [predicate, evalChild(node.trueExpression), evalChild(node.falseExpression)]);
        if (state.stopped || !this.consume('branches', frame, node, state)) return expression('bounded_unknown', raw, [predicate]);
        const yes = this.guarded(frame, node.condition, state, 'branch', predicate, true);
        const no = this.guarded(frame, node.condition, state, 'branch', predicate, false);
        const whenTrue = this.evaluate(node.trueExpression, frame, yes, options);
        const whenFalse = this.evaluate(node.falseExpression, frame, no, options);
        const merged = this.join(frame, node, [yes.stopped ? null : yes, no.stopped ? null : no]);
        if (!merged) state.stopped = true;
        else {
          state.env = merged.env;
          state.guards = merged.guards;
        }
        if (yes.stopped) return whenFalse;
        if (no.stopped) return whenTrue;
        return this.choose([whenTrue, whenFalse], [yes.guards, no.guards]);
      }
      case 'Assignment': {
        const value = evalChild(node.rightHandSide);
        if (!options.silent && !state.stopped) this.assignment(node, frame, state, value);
        return value;
      }
      case 'FunctionCall':
        return this.functionCall(node, frame, state, options);
      default:
        return expression('source_expression', raw, children(node).map(evalChild));
    }
  }

  arguments(call, decl, frame, state, options) {
    const provided = (call.arguments || []).map((arg) => this.evaluate(arg, frame, state, options));
    if (!decl || decl.nodeType === 'StructDefinition' || !call.names?.length) return provided;
    return formals(decl).map((param) => provided[call.names.indexOf(param.name)]);
  }

  storagePath(n, frame, state) {
    const node = unwrap(n);
    if (!node) return null;
    if (node.nodeType === 'IndexAccess' || node.nodeType === 'MemberAccess') {
      const parent = this.storagePath(node.baseExpression || node.expression, frame, state);
      if (!parent) return null;
      const element = node.nodeType === 'IndexAccess' ?
        {kind: 'index', key_type: type(node.indexExpression),
          key: reduceValue(this.evaluate(node.indexExpression, frame, state, {silent: true}))} :
        {kind: 'member', name: node.memberName, declaration_id: node.referencedDeclaration};
      return {...parent, segments: [...parent.segments, element]};
    }
    const id = node.referencedDeclaration;
    const decl = this.model.declarations.get(id);
    if (decl?.stateVariable) {
      return {root: {declaration_id: id, name: decl.name, type: type(decl),
        contract: this.model.owners.get(id)?.name || null, evidence: this.model.evidence(decl)}, segments: []};
    }
    return state.env.get(id)?.storagePath || null;
  }

  pathText(path) {
    return path.root.name + path.segments.map((part) =>
      part.kind === 'index' ? '[' + (part.key?.text || '?') + ']' : '.' + part.name).join('');
  }

  assignment(node, frame, state, value) {
    const lhs = node.leftHandSide;
    const rhs = unwrap(node.rightHandSide);
    const local = this.model.declarations.get(lhs.referencedDeclaration);
    if (node.operator === '=' && lhs.nodeType === 'Identifier' && local?.storageLocation === 'storage' &&
        !local.stateVariable) {
      const assigned = this.storagePath(rhs, frame, state);
      if (assigned) state.env.set(local.id, expression('storage_alias', this.pathText(assigned), [value],
        {storagePath: assigned}));
      else {
        state.env.set(local.id, expression('unbound_storage_alias', local.name, [value]));
        this.unknown(frame, node, state, 'storage_alias_unresolved');
      }
      return;
    }
    if (lhs.nodeType === 'TupleExpression') {
      lhs.components.forEach((part, i) => {
        if (part) this.write(part, node, frame, state, value?.parts?.[i] ||
          expression('tuple_element', (value?.text || '?') + '.' + i, [value]), node.operator);
      });
      return;
    }
    let delta = ['+=', '-='].includes(node.operator) ? value : null;
    let operation = node.operator;
    if (node.operator === '=' && rhs?.nodeType === 'BinaryOperation' && ['+', '-'].includes(rhs.operator) &&
        this.model.text(rhs.leftExpression).trim() === this.model.text(lhs).trim()) {
      delta = this.evaluate(rhs.rightExpression, frame, state, {silent: true});
      operation = rhs.operator + '=';
    }
    if (node.operator === '=' && rhs?.nodeType === 'FunctionCall') {
      const head = callable(rhs), decl = this.model.declarations.get(head.referencedDeclaration);
      const arithmetic = value.arithmetic, operator = head.memberName === 'add' ? '+' : '-';
      if (['add', 'sub'].includes(head.memberName) &&
          this.model.owners.get(decl?.id)?.contractKind === 'library' &&
          this.model.text(head.expression).trim() === this.model.text(lhs).trim() &&
          arithmetic?.operator === operator &&
          valKey(arithmetic.operands[0]) === valKey(this.evaluate(lhs, frame, state, {silent: true}))) {
        delta = this.evaluate(rhs.arguments[0], frame, state, {silent: true});
        if (valKey(arithmetic.operands[1]) === valKey(delta)) operation = operator + '=';
        else delta = null;
      }
    }
    this.write(lhs, node, frame, state, value, operation, delta);
  }

  write(target, witness, frame, state, value, operator, delta) {
    const path = this.storagePath(target, frame, state);
    if (path) {
      const byOperation = {'+=': 'add', '++': 'add', '-=': 'subtract', '--': 'subtract', '=': 'set', delete: 'delete'};
      const ledger = this.model.ledgers.get(path.root.declaration_id) || null;
      this.effect(frame, witness, state, {kind: 'state_write', storage: path, target: this.pathText(path),
        target_type: type(target),
        source_operator: witness.operator, operation: byOperation[operator] || operator, ledger,
        value: reduceValue(value), delta: reduceValue(delta), execution_address: reduceValue(frame.execution)});
      return;
    }
    const id = target.referencedDeclaration;
    const direct = this.model.declarations.get(id);
    if (target.nodeType === 'Identifier' && direct?.nodeType === 'VariableDeclaration') {
      const prior = state.env.get(id);
      state.env.set(id, ['=', '++', '--', 'delete'].includes(operator) ? value
        : expression('compound', '(' + (prior?.text || direct.name) + ' ' + operator.slice(0, -1) +
          ' ' + value.text + ')', [prior, value]));
    } else if (typeOf(target).includes('_storage')) {
      this.unknown(frame, witness, state, 'state_write_target_unresolved');
    } else {
      // Retain uncertainty if a tracked memory object is mutated through a field/index or alias.
      let parent = target;
      while (parent?.expression || parent?.baseExpression) parent = parent.expression || parent.baseExpression;
      const root = parent?.referencedDeclaration;
      const prior = state.env.get(root);
      if (prior) {
        const invalidated = prior.fields || prior.parts;
        state.env.set(root, expression('mutable_local', parent.name || prior.text, [prior, value]));
        if (invalidated) this.unknown(frame, witness, state, 'mutable_memory_aggregate_unmodeled');
      }
    }
  }

  functionCall(call, frame, state, options) {
    const head = callable(call);
    const decl = this.model.declarations.get(head.referencedDeclaration);
    const args = this.arguments(call, decl, frame, state, options);
    const name = head.name || head.memberName || this.model.text(head);
    const address = head.nodeType === 'MemberAccess'
      ? this.evaluate(head.expression, frame, state, options) : null;
    const label = (address ? address.text + '.' : '') + name + '(' + argsText(args) + ')';
    const opaque = () => expression('call_expression', label, [address, ...args]);

    if (call.kind === 'typeConversion') {
      if (args.length === 1 && (type(call).startsWith('contract ') ||
          (type(call) === 'address' && (type(call.arguments[0]).startsWith('contract ') ||
           args[0].kind === 'entry_contract' || args[0].kind === 'external_instance'))))
        return {...args[0], cast_type: type(call)};
      return expression('type_conversion', this.model.text(head) + '(' + argsText(args) + ')', args);
    }
    if (call.kind === 'structConstructorCall' && decl?.nodeType === 'StructDefinition') {
      const values = call.names?.length ? decl.members.map((member) => args[call.names.indexOf(member.name)]) : args;
      return expression('struct', name + '(' + argsText(values) + ')', values,
        {fields: new Map(decl.members.map((member, i) => [member.id, values[i]]))});
    }
    if (name === 'encodeWithSelector' && head.expression?.name === 'abi') {
      const selector = call.arguments[0];
      if (selector?.memberName === 'selector') {
        const method = this.model.declarations.get(selector.expression.referencedDeclaration);
        if (method?.nodeType === 'FunctionDefinition')
          return {...opaque(), abi: {method, args: args.slice(1), evidence: this.model.evidence(call)}};
      }
    }
    if (options.silent || state.stopped) return opaque();
    if (!decl && head.nodeType === 'Identifier' && ['require', 'assert'].includes(name) && args.length) {
      state.guards.push(this.condition(frame, call.arguments[0], state, name, args[0], true,
        {statement_evidence: this.model.evidence(call)}));
      return args[0];
    }
    if (name === 'revert' && !decl && head.nodeType === 'Identifier') {
      state.stopped = true;
      return opaque();
    }
    if (head.nodeType === 'NewExpression') {
      if (!type(call).startsWith('contract '))
        return expression('memory_allocation', this.model.text(call), args);
      this.effect(frame, call, state, {kind: 'creation_intent', requested_type: type(call),
        arguments: args.map(reduceValue)}, 'typed_creation');
      this.unknown(frame, call, state, 'constructor_body_not_entered');
      return opaque();
    }
    if (head.nodeType === 'MemberAccess' && !decl &&
        ['call', 'staticcall', 'delegatecall', 'send', 'transfer'].includes(name) &&
        /^address(?: payable)?$/.test(type(head.expression)))
      return this.externalCall(call, head, null, args, address, frame, state, options, true);
    if (!decl || !['FunctionDefinition', 'VariableDeclaration'].includes(decl.nodeType)) {
      if (/t_function_(internal|external)/.test(typeOf(head)))
        this.unknown(frame, call, state, 'function_pointer_target_unresolved');
      return opaque();
    }

    const owner = this.model.owners.get(decl.id);
    const library = owner?.contractKind === 'library';
    const superCall = head.expression?.name === 'super';
    const isMember = head.nodeType === 'MemberAccess';
    const remote = isMember && !superCall && !library &&
      (typeOf(head).includes('function_external') || decl.nodeType === 'VariableDeclaration');
    if (remote) return this.externalCall(call, head, decl, args, address, frame, state, options, false);
    if (decl.nodeType !== 'FunctionDefinition') return opaque();

    const withReceiver = library && isMember && head.expression.referencedDeclaration !== owner.id &&
      !type(head.expression).startsWith('type(library ');
    const bound = withReceiver ? [address, ...args] : args;
    let dest = decl;
    const qualified = isMember && type(head.expression).startsWith('type(contract ');
    if (!superCall && !qualified && decl.virtual && !library)
      dest = this.model.method(frame.host, signature(decl)) || decl;
    const kind = library
      ? (['external', 'public'].includes(decl.visibility) ? 'library_delegatecall' : 'library_internal')
      : 'internal';
    if (!dest.body) {
      this.unknown(frame, call, state, 'compiled_callable_body_missing');
      return opaque();
    }
    if (!this.allowFrame(frame, call, state)) return opaque();
    for (let cursor = frame; cursor; cursor = cursor.parent) {
      if (cursor.decl?.id === dest.id && cursor.host?.id === frame.host?.id) {
        this.unknown(frame, call, state, 'recursive_call_not_expanded', {}, true);
        return opaque();
      }
    }

    const nested = this.frame({kind, decl: dest, host: frame.host, parent: frame, callsite: call,
      receiver: address, execution: frame.execution, sender: frame.sender, value: frame.value, args: bound}, state);
    if (kind === 'library_delegatecall')
      this.unknown(nested, call, state, 'linked_library_runtime_identity_unverified');
    const result = this.run(nested, state);
    if (kind === 'library_delegatecall') return opaque();
    if (result.success) state.guards = result.success.guards;
    else if (!this.truncated) state.stopped = true;
    if (!result.value) return opaque();
    const arithmetic = result.value.arithmetic ||
      (result.value.kind === 'binary' && {operator: result.value.operator, operands: result.value.operands});
    return expression('internal_result', label, [result.value],
      {return_frame: nested.id, parts: result.value.parts, fields: result.value.fields, abi: result.value.abi,
        alternatives: result.value.alternatives, arithmetic});
  }

  externalCall(call, head, decl, args, receiver, frame, state, options, lowLevel) {
    const name = head.memberName;
    const callOptions = call.expression.nodeType === 'FunctionCallOptions' ? call.expression : null;
    const valueNode = callOptions?.options[callOptions.names.indexOf('value')];
    const callValue = valueNode ? this.evaluate(valueNode, frame, state, options)
      : lowLevel && ['send', 'transfer'].includes(name) ? args[0] : zero;
    const delegate = lowLevel && name === 'delegatecall';
    const self = head.expression.name === 'this';
    const execution = delegate || self ? frame.execution :
      expression('external_instance', receiver.text, [receiver], {
        receiver_kind: receiver.kind, alternatives: receiver.alternatives, return_frame: receiver.return_frame,
      });
    const sender = delegate ? frame.sender : frame.execution;
    const value = delegate ? frame.value : callValue;
    const target = this.model.contractType(head.expression);
    const current = this.allowFrame(frame, call, state)
      ? this.frame({kind: lowLevel ? 'low_level' : 'external', decl, host: self ? frame.host : target,
        callsite: call, parent: frame, receiver, execution, sender, value, args,
        note: self ? 'source_self_call' : lowLevel ? 'low_level_callsite' : 'typed_callsite'}, state)
      : frame;
    const label = receiver.text + '.' + name + '(' + argsText(args) + ')';
    const ret = expression('external_result', label, [receiver, ...args],
      {external_frame: current !== frame ? current.id : null, origins: unique([...(receiver.origins || []),
        ...args.flatMap((arg) => arg?.origins || []), ...(current !== frame ? ['return:' + current.id] : [])])});
    const outcome = options.caught ? 'attempt_caught' : 'attempt';
    const semantics = lowLevel && name === 'call' && args[0]?.abi
      ? callSemantics(args[0].abi.method, args[0].abi.args, receiver, sender, this.model)
      : callSemantics(decl, args, receiver, sender, this.model);
    if (semantics) {
      const evidence = lowLevel ? {encoding_evidence: args[0].abi.evidence,
        selector_declaration_evidence: this.model.evidence(args[0].abi.method)} : {};
      this.effect(current, call, state, {...semantics, ...evidence, outcome, return_value: reduceValue(ret)},
        lowLevel ? 'resolved_abi_selector_intent' : 'typed_interface_intent');
    } else if (lowLevel && (valueNode || ['send', 'transfer'].includes(name))) {
      this.effect(current, call, state, {kind: 'native_transfer_intent', from: reduceValue(frame.execution),
        to: reduceValue(receiver), amount: reduceValue(callValue), outcome}, 'observed_native_value_call');
    } else {
      this.effect(current, call, state, {kind: lowLevel ? 'low_level_call' : 'external_call',
        target: reduceValue(receiver), method: name, arguments: args.map(reduceValue), outcome,
        return_value: reduceValue(ret)}, lowLevel ? 'observed_low_level_call' : 'typed_callsite');
    }

    if (self && decl?.nodeType === 'FunctionDefinition' && decl.body && current !== frame) {
      const resolved = this.model.method(frame.host, signature(decl)) || decl;
      if (resolved.id === decl.id && !frame.path.some((id) =>
        this.frames[Number(id.split(':')[1]) - 1].declaration?.id === decl.id)) {
        const result = this.run(current, state);
        if (result.success && !options.caught) state.guards = result.success.guards;
        return ret;
      }
    }

    if (!lowLevel && target?.contractKind === 'contract' && decl?.nodeType === 'FunctionDefinition' &&
        !['view', 'pure'].includes(decl.stateMutability)) {
      const compatible = this.model.method(target, signature(decl));
      if (compatible?.body && current !== frame && this.allowFrame(current, call, state)) {
        const model = this.frame({kind: 'external_candidate', decl: compatible, host: target, parent: current,
          callsite: call, receiver, execution, sender, value, args,
          note: 'typed_compatible_body_runtime_instance_unverified'}, state);
        this.unknown(current, call, state, 'external_instance_identity_unverified', {candidate_frame: model.id});
        this.run(model, state);
        return ret;
      }
    }
    if (lowLevel || !['view', 'pure'].includes(decl?.stateMutability))
      this.unknown(current, call, state, lowLevel ? 'low_level_target_implementation_unbound' :
        'external_target_implementation_unbound');
    return ret;
  }

  deriveLedgerEffects() {
    const writes = this.effects.filter((effect) => effect.kind === 'state_write');
    const rows = new Map();
    for (const row of writes) {
      if (!rows.has(row.frame)) rows.set(row.frame, []);
      rows.get(row.frame).push(row);
    }
    const prefixPath = (a, b) => a.conditions.every((id, i) => id === b.conditions[i]);
    const samePath = (a, b) => a.conditions.length === b.conditions.length && prefixPath(a, b);
    const indexKeys = (row) => row.storage.segments.filter((segment) => segment.kind === 'index').map((segment) => segment.key);
    const deltaKey = (row) => JSON.stringify([row.delta?.text, row.delta?.origins]);
    const derived = (kind, witnesses, fields, guardedBy = witnesses[0]) => {
      const first = witnesses[0];
      this.effects.push({id: 'effect:' + (this.effects.length + 1), kind, frame: first.frame, path: first.path,
        conditions: guardedBy.conditions, evidence: first.evidence, confidence: 'derived_from_storage_writes',
        implementation_scope: first.implementation_scope, basis_effects: witnesses.map((item) => item.id), ...fields});
    };
    for (const group of rows.values()) {
      for (const item of group) {
        if (item.ledger?.role === 'allowance' && indexKeys(item).length === 2) {
          const [owner, spender] = indexKeys(item);
          derived('allowance_write', [item], {owner, spender, value: item.value,
            delta: item.delta, operation: item.operation, asset: item.execution_address});
        }
        if (item.ledger?.role === 'supply')
          derived('supply_change', [item], {asset: item.execution_address, value: item.value,
            delta: item.delta, operation: item.operation});
        const [first, second] = item.storage.segments.filter((segment) => segment.kind === 'index');
        if (item.operation !== 'set' || item.target_type !== 'bool' || item.value?.text !== 'true' ||
            first?.key_type !== 'bytes32' || second?.key_type !== 'address') continue;
        const grant = this.effects.find((effect) => effect.kind === 'event' && effect.name === 'RoleGranted' &&
          effect.frame === item.frame && effect.evidence.start_byte > item.evidence.start_byte &&
          prefixPath(item, effect) && effect.arguments.length === 3 &&
          valKey(effect.arguments[0]) === valKey(first.key) && valKey(effect.arguments[1]) === valKey(second.key));
        if (grant) derived('role_grant', [item, grant], {role: first.key, account: second.key,
          event_actor: grant.arguments[2], contract: item.execution_address}, grant);
      }
      const credits = group.filter((row) => row.ledger?.role === 'balance' && row.operation === 'add' &&
        indexKeys(row).length === 1);
      const debits = group.filter((row) => row.ledger?.role === 'balance' && row.operation === 'subtract' &&
        indexKeys(row).length === 1);
      for (const credit of credits) {
        const compatible = debits.filter((debit) => debit.storage.root.declaration_id === credit.storage.root.declaration_id &&
          debit.evidence.start_byte < credit.evidence.start_byte && prefixPath(debit, credit));
        if (compatible.length === 1) {
          const [debit] = compatible;
          derived('balance_movement', [debit, credit], {asset: credit.execution_address,
            from: indexKeys(debit)[0], to: indexKeys(credit)[0], debit_amount: debit.delta,
            credit_amount: credit.delta, equal_delta_expression: deltaKey(debit) === deltaKey(credit)}, credit);
        }

        const supply = group.find((row) => row.ledger?.role === 'supply' && row.operation === 'add' &&
          samePath(credit, row) && deltaKey(credit) === deltaKey(row));
        const event = this.effects.find((event) => event.kind === 'event' && event.name === 'Transfer' &&
          event.frame === credit.frame && samePath(credit, event) &&
          /^address\(0(?:x0+)?\)$/.test(event.arguments[0]?.text) &&
          valKey(event.arguments[1]) === valKey(indexKeys(credit)[0]) &&
          valKey(event.arguments[2]) === valKey(credit.delta));
        if (supply && event) derived('issuance', [credit, supply, event], {
          asset: credit.execution_address, receiver: indexKeys(credit)[0], amount: credit.delta,
        });
      }
      for (const balance of group.filter((row) => row.ledger?.role === 'balance' &&
        row.operation === 'set' && indexKeys(row).length === 1)) {
        const prior = this.effects[Number(balance.id.split(':')[1]) - 2];
        const supply = prior?.frame === balance.frame && prior.ledger?.role === 'supply' &&
          prior.operation === 'set' && prior.storage.root.declaration_id === balance.value?.declaration_id &&
          prior.evidence.start_byte < balance.evidence.start_byte && samePath(prior, balance) ? prior : null;
        if (supply) derived('supply_and_balance_set', [balance, supply], {
          asset: balance.execution_address, receiver: indexKeys(balance)[0], supply_value: supply.value,
          balance_value: balance.value, relation: 'same_frame_balance_assignment_reads_supply',
        });
      }
    }
  }
}

function extract(units, target, options = {}) {
  return new Engine(units, options).extract(target);
}

module.exports = {extract, DEFAULT_LIMITS};
