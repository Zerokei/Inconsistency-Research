'use strict';

const { walk, nodes } = require('./73-ast.cjs');
const { analyzeProject } = require('./204-engine.cjs');
const { assemblyWrites, getterPath, yulAssignments } = require('./204-fixed-slots.cjs');
const { paymentUses } = require('./190-payment-uses.cjs');

const type = n => n?.typeDescriptions?.typeString || '';
const addressType = n => /^(?:address(?: payable)?$|contract )/.test(type(n));
const input = v => v === 'c' || /^p\d+$/.test(v);
const noGuard = { must: [], some: [] };

// Use declaration IDs for fields, including shadowed and inherited declarations.
// Keys keep their own symbolic values: separate invocations may select the same market.
function storagePath(m, n, env, lookup, value) {
  if (!n) return null;
  if (n.nodeType === 'FunctionCall' && n.kind === 'typeConversion' && n.arguments.length === 1)
    return storagePath(m, n.arguments[0], env, lookup, value);
  if (n.nodeType === 'IndexAccess' || n.nodeType === 'MemberAccess') {
    const base = storagePath(m, n.baseExpression || n.expression, env, lookup, value);
    if (!base) return null;
    if (n.nodeType === 'MemberAccess') {
      if (!(n.referencedDeclaration >= 0)) return null;
      base.shape += '.' + n.referencedDeclaration;
      base.label += '.' + n.memberName;
    } else {
      let key = value(m, n.indexExpression, env);
      if (n.indexExpression?.nodeType === 'Literal' && key === '?') key = 'literal:' + n.indexExpression.value;
      base.keys.push(key);
      base.shape += '[]';
      base.label += '[]';
    }
    return base;
  }
  const slot = lookup(m, n, env);
  if (!slot || slot.n.constant || slot.n.mutability === 'immutable') return null;
  return { shape: slot.token, label: slot.n.name, keys: [], declaration: slot };
}

// Use solc function kinds, independent of the ABI method's name or mutability.
function externalReceiver(call) {
  if (call.nodeType !== 'FunctionCall' || call.kind === 'typeConversion') return null;
  let head = call.expression;
  if (head.nodeType === 'FunctionCallOptions') head = head.expression;
  // Legacy Solidity encodes .value(...)/.gas(...) as nested option setters.
  while (head.nodeType === 'FunctionCall' && head.expression?.nodeType === 'MemberAccess'
         && /^t_function_(?:setvalue|setgas)_/.test(head.expression.typeDescriptions?.typeIdentifier || '')) {
    head = head.expression.expression;
  }
  if (head.nodeType !== 'MemberAccess') return null;
  const kind = head.typeDescriptions?.typeIdentifier || '';
  const receiver = head.expression;
  if (!addressType(receiver) || kind.includes('bound_to')) return null;
  if (/^t_function_external_/.test(kind)) return {receiver, kind: 'interface_call'};
  if (/^t_function_bare(?:call|callcode|staticcall|delegatecall)_/.test(kind))
    return {receiver, kind: 'low_level_call'};
  return null;
}

function usesIn(method, context) {
  const uses = [];
  const env = context.formalBindings(method);
  const aliases = new Map();
  const mutated = new Set();
  for (const n of walk(method.n.body)) {
    if (n.nodeType === 'VariableDeclarationStatement' && n.declarations.length === 1 && n.initialValue)
      aliases.set(n.declarations[0]?.id, n.initialValue);
    if (n.nodeType === 'Assignment' || (n.nodeType === 'UnaryOperation' && ['delete', '++', '--'].includes(n.operator)))
      for (const target of walk(n.leftHandSide || n.subExpression)) mutated.add(target.referencedDeclaration);
  }
  const assemblyMutations = yulAssignments(method.n.body);
  function use(node, call, kind) {
    if (!addressType(node)) return;
    const seen = new Set();
    while (node?.nodeType === 'Identifier' && aliases.has(node.referencedDeclaration)
           && !mutated.has(node.referencedDeclaration) && !seen.has(node.referencedDeclaration)) {
      seen.add(node.referencedDeclaration);
      node = aliases.get(node.referencedDeclaration);
    }
    let path = storagePath(method, node, env, context.lookup, context.symbolicValue);
    if (!path && ['interface_call', 'low_level_call'].includes(kind)
        && ![...seen].some(id => assemblyMutations.has(id))) {
      path = getterPath(method, node, context);
    }
    if (path) uses.push({ path, kind, method, node: call });
  }
  function visit(node) {
    const target = externalReceiver(node);
    if (target) use(target.receiver, node, target.kind);
    for (const payment of paymentUses(node, method.u)) use(payment.node, node, payment.kind);
    for (const child of nodes(node)) visit(child);
  }
  visit(method.n.body);
  return uses;
}

function externalSurface(method, host, exposed) {
  if(exposed) return exposed.get(method.n)?.includes(host) || false;
  const f = method.n;
  return method.fn && f.body && !f.isConstructor && f.kind !== 'constructor'
    && ['public', 'external', 'default'].includes(f.visibility)
    && host.line.includes(method.c)
    && !host.line.slice(0, host.line.indexOf(method.c)).some(c => c.methods.some(x =>
      x.fn && x.n.name === f.name && x.n.kind === f.kind && x.params.length === method.params.length
      && x.params.every((p, i) => type(p) === type(method.params[i]))));
}

function reachableUses(host, ctx, cache) {
  const todo = host.line.flatMap(c => c.methods.filter(m => externalSurface(m, host, ctx.exposed))).map(m => ({
    method: m, args: m.params.map((_, i) => 'p' + i),
  }));
  const seen = new Set();
  const used = new Set();
  const uses = [];
  for (const {method, args} of todo) {
    const identity = JSON.stringify([method.i, args]);
    if (seen.has(identity) || !method.n.body) continue;
    seen.add(identity);
    if (!cache.has(method.i)) cache.set(method.i, usesIn(method, ctx));
    for (const u of cache.get(method.i)) {
      const keys = u.path.keys.map(k => ctx.sub(k, args));
      const useId = JSON.stringify([method.i, u.node.id, u.kind, u.path.shape, keys]);
      if (!used.has(useId)) {
        used.add(useId);
        uses.push({...u, path: {...u.path, keys}});
      }
    }
    const bind = n => ctx.sub(ctx.symbolicValue(method, n, ctx.formalBindings(method)), args);
    for (const n of walk(method.n.body)) {
      if (n.nodeType !== 'FunctionCall') continue;
      const callee = ctx.resolveLocalMethod(method, n.expression, n.arguments.length);
      if (callee) todo.push({method: callee, args: n.arguments.map(bind)});
    }
    for (const inv of method.n.modifiers || []) {
      const mod = ctx.resolveLocalMethod(method, inv.modifierName, inv.arguments?.length || 0, true);
      if (mod) todo.push({method: mod, args: (inv.arguments || []).map(bind)});
    }
  }
  return uses;
}

function matchKeys(writer, reader) {
  const fixed = k => /^(?:fixed\d+$|z$|literal:)/.test(k);
  return writer.length === reader.length && writer.every((k, i) =>
    k !== '?' && reader[i] !== '?' && (k === reader[i] || !fixed(k) || !fixed(reader[i])));
}

// For aggregates the read-side address leaf supplies the projection. Only the
// final array index may be unknown, and only when the entire array was written.
function projection(write, use) {
  const read = use.path;
  const base = write.path.shape;
  if (write.form === 'struct_constructor_member')
    return read.shape === base && ['interface_call', 'settlement_asset'].includes(use.kind);
  if (write.form === 'whole_array') return read.shape === base + '[]';
  if (write.form === 'whole_struct')
    return read.shape.startsWith(base + '.') && /^(?:\.\d+)+$/.test(read.shape.slice(base.length));
  return read.shape === base;
}

// Declaration IDs are local to a compilation. Use the defining source unit for
// this rule, so separately compiled inputs cannot share a struct by accident.
function constructorWrites(definition, call, path, symbol) {
  if (!definition) return null;
  const {members} = definition;
  if (members.length !== call.arguments.length) return null;
  const names = call.names || [];
  if (names.length && (new Set(names).size !== members.length ||
      !members.every(member => names.includes(member.name)))) return null;
  const writes = [];
  for (const [index, member] of members.entries()) {
    if (!addressType(member) || member.typeName.nodeType === 'ArrayTypeName') continue;
    const arg = call.arguments[names.length ? names.indexOf(member.name) : index];
    const origin = symbol(arg);
    if (input(origin)) writes.push({
      path: {...path, shape: path.shape + '.' + member.id, label: path.label + '.' + member.name},
      origins: [origin], form: 'struct_constructor_member',
    });
  }
  return writes.length ? {memberWrites: writes} : null;
}

function assignment(structs, method, node, env, lookup, value) {
  const lhs = node.leftHandSide;
  const rhs = node.rightHandSide;
  const path = storagePath(method, lhs, env, lookup, value);
  if (!path || path.keys.includes('?')) return null;
  const symbol = n => value(method, n, env);
  const addressArray = /^(?:address(?: payable)?|contract [^\s\[]+)\[\d*\](?: |$)/.test(type(lhs));
  if (addressType(lhs) && !addressArray) {
    const origin = symbol(rhs);
    return input(origin) ? {path, origins:[origin]} : null;
  }
  // A constructed value has an independent origin for each address member.
  if (type(lhs).startsWith('struct ') && type(rhs).startsWith('struct ')) {
    if (rhs.kind === 'structConstructorCall') {
      const declaration = structs.get(method.u).get(rhs.expression.referencedDeclaration);
      return constructorWrites(declaration, rhs, path, symbol);
    }
    const origin = symbol(rhs);
    return input(origin) ? {path, origins:[origin], form:'whole_struct'} : null;
  }
  if (!addressArray) return null;
  const sources = rhs.nodeType === 'TupleExpression' && rhs.isInlineArray
    ? rhs.components.filter(addressType) : [rhs];
  const origins = [...new Set(sources.map(symbol).filter(input))];
  return origins.length ? {path, origins, form:'whole_array'} : null;
}

function businessRule(units) {
  const structs = new Map(units.map(u => [u, new Map([...walk(u.tree)]
    .filter(n => n.nodeType === 'StructDefinition').map(n => [n.id, n]))]));
  return {
    assemblyWrites,
    assignment: (...args) => assignment(structs, ...args),
    finish(ctx) {
      const rows = [];
      const cache = new Map();
      // Keep the path guards and source location of the single Solidity write.
      const events = ctx.methods.map(m => m.t.events.flatMap(event => event.memberWrites
        ? event.memberWrites.map(write => ({...event, ...write})) : [event]));
      for (const host of ctx.contracts) {
        if (!host.u.businessTargets?.includes(host.n.name)) continue;
        const uses = reachableUses(host, ctx, cache);
        if (!uses.length) continue;
        const writers = new Set(ctx.methods.filter(m => events[m.i].some(e => e.kind === 'extension'
          && uses.some(u => projection(e, u)))).map(m => m.i));
        // Keep helper and modifier writes reachable from normal external entry points.
        let previous;
        do {
          previous = writers.size;
          for (const m of ctx.methods)
            if (events[m.i].some(e => e.kind === 'call' && writers.has(e.to))) writers.add(m.i);
        } while (writers.size !== previous);
        for (const entry of ctx.roots.filter(m => writers.has(m.i) && host.line.includes(m.c) && externalSurface(m, host, ctx.exposed))) {
          const todo = [{ m: entry, args: entry.params.map((_, i) => 'p' + i), guard: noGuard, dirty: [] }];
          const seen = new Set();
          for (const { m, args, guard, dirty } of todo) {
            const id = JSON.stringify([m.i, args, guard.must.slice().sort(), dirty]);
            if (seen.has(id) || m.t.canReturn === false) continue;
            seen.add(id);
            for (const e of events[m.i]) {
              if (!['call', 'extension'].includes(e.kind)) continue;
              const local = ctx.bindGuardArguments(e.g, args);
              const facts = ctx.conjoinGuards(guard, { ...local, must: local.must.filter(k => ctx.originalState(k, new Set(dirty))) });
              if (e.kind === 'call') {
                if (writers.has(e.to)) todo.push({ m: ctx.methods[e.to], args: e.args.map(v => ctx.sub(v, args)),
                  guard: facts, dirty: [...new Set([...dirty, ...e.dirtyBefore])].sort() });
                continue;
              }
              const origins = [...new Set(e.origins.map(o => ctx.sub(o, args)).filter(input))];
              if (!origins.length) continue;
              const keys = e.path.keys.map(k => ctx.sub(k, args));
              const matches = uses.filter(u => projection(e, u) &&
                matchKeys(keys, e.form === 'whole_array' ? u.path.keys.slice(0,-1) : u.path.keys));
              if (!matches.length) continue;
              // A fail-closed check after a write still gates a committed transaction.
              const committed = ctx.conjoinGuards(facts, entry.t.normal);
              const callerGate = committed.must.some(k => {
                const terms = k.split('~');
                return terms.includes('c') && terms.some(t => /^(s\d+$|members:|yul:|self$)/.test(t));
              });
              const status = callerGate ? 'caller_gate_review' : 'candidate';
              const byField = new Map();
              for (const u of matches) {
                const field = e.form === 'fixed_slot' ? e.path.label : u.path.label;
                if (!byField.has(field)) byField.set(field, []);
                byField.get(field).push(u);
              }
              for (const [field, reads] of byField) for (const origin of origins) rows.push({ instance: host.n.name, entry: entry.name, entryLine: entry.u.lineAt(entry.n),
                source: entry.u.sha, writer: m.name, writeLine: m.u.lineAt(e.node), writeSource: m.u.sha,
                field, ...(e.form && {writeForm:e.form, writtenField:e.path.label}), declaration: [e.path.declaration.c.u.sha, e.path.declaration.c.u.lineAt(e.path.declaration.n)],
                ...(e.form === 'fixed_slot' && {storageSlot:e.path.slot, ...e.decode}),
                keys, origin, status, guards: committed.must,
                uses: reads.map(u => ({ kind: u.kind, function: u.method.name, line: u.method.u.lineAt(u.node),
                  source: u.method.u.sha, keys: u.path.keys, ...(u.path.read && {slotRead:u.path.read}) })) });
            }
          }
        }
      }
      return rows;
    },
  };
}

// The original A-only caller and output stay available. B requires typed units
// and an explicit list of production storage hosts for each source.
function analyze(units) {
  for (const u of units) {
    if (!['typed', 'pinned_typed'].includes(u.mode)) throw Error('Rule B requires a typed AST');
    if (!Array.isArray(u.businessTargets)) throw Error('Missing production contract scope');
    for (const name of u.businessTargets) {
      if (!u.tree.nodes.some(n => n.nodeType === 'ContractDefinition' && n.name === name && n.contractKind === 'contract'))
        throw Error('Production contract missing from typed unit: ' + name);
    }
  }
  const { hits, extension } = analyzeProject(units, businessRule(units));
  return { A: hits, B: extension };
}
module.exports = { analyze };
