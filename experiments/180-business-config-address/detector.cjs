'use strict';

const { walk, nodes } = require('../73-smt-path-feasibility/ast.cjs');
const { analyzeProject } = require('../75-authority-slot-writes/detector.cjs');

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
      if (key === '?') return null;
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

const transfers = new Set(['transfer', 'safeTransfer', 'transferFrom', 'safeTransferFrom']);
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
  function use(node, call, kind) {
    if (!addressType(node)) return;
    const seen = new Set();
    while (node?.nodeType === 'Identifier' && aliases.has(node.referencedDeclaration)
           && !mutated.has(node.referencedDeclaration) && !seen.has(node.referencedDeclaration)) {
      seen.add(node.referencedDeclaration);
      node = aliases.get(node.referencedDeclaration);
    }
    const path = storagePath(method, node, env, context.lookup, context.symbolicValue);
    if (path) uses.push({ path, kind, method, node: call });
  }
  function visit(node, parent) {
    if (node.nodeType === 'FunctionCall' && node.expression.nodeType === 'MemberAccess') {
      const { memberName: name, expression: receiver } = node.expression;
      const args = node.arguments;
      if (['transfer', 'send'].includes(name) && args.length === 1 && /^address/.test(type(receiver))) {
        use(receiver, node, 'native_payment_recipient');
      } else if (transfers.has(name) && args.length >= 2) {
        use(receiver, node, 'settlement_asset');
        use(args[name.endsWith('From') ? 1 : 0], node, 'token_payment_recipient');
      } else if (['latestRoundData', 'latestAnswer', 'getRoundData'].includes(name)) {
        use(receiver, node, 'price_source');
      } else if (/\b(view|pure)\b/.test(type(node.expression)) && /^u?int/.test(type(node))
                 && parent?.nodeType === 'BinaryOperation' && ['*', '/', '+', '-'].includes(parent.operator)) {
        use(receiver, node, 'numeric_accounting_input');
      }
    }
    for (const child of nodes(node)) visit(child, node);
  }
  visit(method.n.body, null);
  return uses;
}

function externalSurface(method, host) {
  const f = method.n;
  return method.fn && f.body && !f.isConstructor && f.kind !== 'constructor'
    && ['public', 'external', 'default'].includes(f.visibility)
    && host.line.includes(method.c)
    && !host.line.slice(0, host.line.indexOf(method.c)).some(c => c.methods.some(x =>
      x.fn && x.n.name === f.name && x.n.kind === f.kind && x.params.length === method.params.length
      && x.params.every((p, i) => type(p) === type(method.params[i]))));
}

function reachableUses(host, ctx, cache) {
  const todo = host.line.flatMap(c => c.methods.filter(m => externalSurface(m, host))).map(m => ({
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
      if (!keys.includes('?') && !used.has(useId)) {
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
    k !== '?' && (k === reader[i] || !fixed(k) || !fixed(reader[i])));
}

function businessRule() {
  return {
    assignment(method, node, env, lookup, value) {
      if (!addressType(node.leftHandSide)) return null;
      const path = storagePath(method, node.leftHandSide, env, lookup, value);
      if (!path) return null;
      const origin = value(method, node.rightHandSide, env);
      return input(origin) ? { path, origin } : null;
    },
    finish(ctx) {
      const rows = [];
      const cache = new Map();
      for (const host of ctx.contracts) {
        if (!host.u.businessTargets?.includes(host.n.name)) continue;
        const uses = reachableUses(host, ctx, cache);
        if (!uses.length) continue;
        const writers = new Set(ctx.methods.filter(m => m.t.events.some(e => e.kind === 'extension'
          && uses.some(u => u.path.shape === e.path.shape))).map(m => m.i));
        // Keep helper and modifier writes reachable from normal external entry points.
        let previous;
        do {
          previous = writers.size;
          for (const m of ctx.methods)
            if (m.t.events.some(e => e.kind === 'call' && writers.has(e.to))) writers.add(m.i);
        } while (writers.size !== previous);
        for (const entry of ctx.roots.filter(m => writers.has(m.i) && host.line.includes(m.c) && externalSurface(m, host))) {
          const todo = [{ m: entry, args: entry.params.map((_, i) => 'p' + i), guard: noGuard, dirty: [] }];
          const seen = new Set();
          for (const { m, args, guard, dirty } of todo) {
            const id = JSON.stringify([m.i, args, guard.must.slice().sort(), dirty]);
            if (seen.has(id) || m.t.canReturn === false) continue;
            seen.add(id);
            for (const e of m.t.events) {
              if (!['call', 'extension'].includes(e.kind)) continue;
              const local = ctx.bindGuardArguments(e.g, args);
              const facts = ctx.conjoinGuards(guard, { ...local, must: local.must.filter(k => ctx.originalState(k, new Set(dirty))) });
              if (e.kind === 'call') {
                if (writers.has(e.to)) todo.push({ m: ctx.methods[e.to], args: e.args.map(v => ctx.sub(v, args)),
                  guard: facts, dirty: [...new Set([...dirty, ...e.dirtyBefore])].sort() });
                continue;
              }
              const origin = ctx.sub(e.origin, args);
              if (!input(origin)) continue;
              const keys = e.path.keys.map(k => ctx.sub(k, args));
              const matches = uses.filter(u => u.path.shape === e.path.shape && matchKeys(keys, u.path.keys));
              if (!matches.length) continue;
              // A fail-closed check after a write still gates a committed transaction.
              const committed = ctx.conjoinGuards(facts, entry.t.normal);
              const personal = keys.length === 1 && ctx.proves(committed, 'c', keys[0]);
              const callerGate = committed.must.some(k => {
                const terms = k.split('~');
                return terms.includes('c') && terms.some(t => /^(s\d+$|members:|yul:|self$)/.test(t));
              });
              // A gate on another role or a caller-keyed payment is evidence for triage;
              // neither proves ownership of every economic effect in this contract.
              const status = callerGate ? 'caller_gate_review' :
                personal && matches.every(u => u.kind.endsWith('payment_recipient')) ? 'personal_payout_review' : 'candidate';
              rows.push({ instance: host.n.name, entry: entry.name, entryLine: entry.u.lineAt(entry.n),
                source: entry.u.sha, writer: m.name, writeLine: m.u.lineAt(e.node), writeSource: m.u.sha,
                field: e.path.label, declaration: [e.path.declaration.c.u.sha, e.path.declaration.c.u.lineAt(e.path.declaration.n)],
                keys, origin, status, guards: committed.must,
                uses: matches.map(u => ({ kind: u.kind, function: u.method.name, line: u.method.u.lineAt(u.node),
                  source: u.method.u.sha, keys: u.path.keys })) });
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
  const { hits, extension } = analyzeProject(units, businessRule());
  return { A: hits, B: extension };
}
module.exports = { analyze };
