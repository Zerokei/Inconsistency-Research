'use strict';
const {
  walk,
  nodes,
  callable,
} = require('../../73-smt-path-feasibility/ast.cjs');
// Keep one shortest witness per origin, response pair and abstract array element.
const merge = (...groups) => {
  const m = new Map();
  for (const group of groups)
    for (const x of group || []) {
      const k = [x.source, x.first, x.last, x.index, x.element].join('/');
      if (!m.has(k) || m.get(k).trace.length > x.trace.length) m.set(k, x);
    }
  return [...m.values()];
};
const stamped = (v, step) =>
  v.map((x) => ({ ...x, trace: [...x.trace, step] }));
const scalar = (n) => n?.typeDescriptions?.typeString || '';
const addressLike = (n) => /^(address\b|contract\s)/.test(scalar(n));
const exprBase = (n) =>
  n?.nodeType === 'IndexAccess'
    ? exprBase(n.baseExpression)
    : n?.nodeType === 'MemberAccess'
      ? exprBase(n.expression)
      : n;
const ref = (n) => n?.referencedDeclaration;
const sender = (n) =>
  n?.nodeType === 'MemberAccess' &&
  n.expression.name === 'msg' &&
  n.memberName === 'sender';
const index = (n) => (n?.nodeType === 'Literal' ? String(n.value) : '*');
function analyze(unit) {
  const stats = { roots: 0, frames: 0, recursion: 0, depth: 0, budget: 0 },
    entries = [];
  if (!['typed', 'pinned_typed'].includes(unit.mode)) return { stats, entries };
  const defs = new Map([...walk(unit.tree)].map((n) => [n.id, n]));
  const functions = new Map();
  for (const c of unit.tree.nodes.filter(
    (n) => n.nodeType === 'ContractDefinition',
  ))
    for (const f of c.nodes.filter(
      (n) =>
        n.body &&
        ['FunctionDefinition', 'ModifierDefinition'].includes(n.nodeType),
    ))
      functions.set(f.id, { c, f });
  const at = (n) => unit.lineAt(n);
  const step = (kind, n, name) => [kind, at(n), name];
  for (const { f: root, c } of functions.values()) {
    if (
      c.contractKind !== 'contract' ||
      !['external', 'public'].includes(root.visibility) ||
      root.kind === 'constructor' ||
      root.isConstructor ||
      !root.name ||
      ['view', 'pure'].includes(root.stateMutability) ||
      root.constant ||
      unit.dependency_only.some(
        (d) => d.start_line <= at(root) && at(root) <= d.end_line,
      )
    )
      continue;
    stats.roots++;
    const hits = new Map();
    let frames = 0;
    function emit(v, site, kind, stack, argumentIndex) {
      for (const x of v) {
        if (!x.last) continue;
        const end = step(kind, site, unit.text(site).slice(0, 150));
        if (argumentIndex !== undefined) end.push(argumentIndex);
        const trace = [...x.trace, end];
        if (
          stack.length === 1 &&
          !trace.some((s) => s[0] === 'call' || s[0] === 'modifier')
        )
          continue;
        const k = [
          x.source,
          x.first,
          x.last,
          kind,
          site.id,
          argumentIndex,
        ].join('/');
        if (!hits.has(k) || hits.get(k).length > trace.length)
          hits.set(k, trace);
      }
    }
    function invoke(f, args, stack, ancestry, guards, successContext, onBody) {
      if (stack.includes(f.id)) {
        stats.recursion++;
        return [];
      }
      if (stack.length > 8) {
        stats.depth++;
        return [];
      }
      if (frames >= 1200) {
        stats.budget++;
        return [];
      }
      frames++;
      stats.frames++;
      const chain = [...stack, f.id],
        env = new Map(),
        returns = [];
      const ps = f.parameters.parameters,
        rps = f.returnParameters?.parameters || [];
      ps.forEach((p, i) => env.set(p.id, args[i] || []));
      const fork = (s) => ({
        env: new Map(s.env),
        gates: new Set(s.gates),
        success: s.success,
      });
      function link(n, target, argv, s, kind = 'call', body) {
        const edge = step(kind, n, target.name),
          sub = invoke(
            target,
            argv.map((x) => stamped(x, edge)),
            chain,
            [...ancestry, edge],
            s.gates,
            stamped(s.success, edge),
            body,
          );
        return sub.map((v) => stamped(v, step('return', n, target.name)));
      }
      function val(n, s) {
        return merge(...tuple(n, s));
      }
      function tuple(n, s) {
        if (!n) return [];
        if (sender(n))
          return [
            [
              {
                source: 'msg.sender',
                trace: [...ancestry, step('source', n, 'msg.sender')],
              },
            ],
          ];
        if (n.nodeType === 'Identifier') return [s.env.get(ref(n)) || []];
        if (n.nodeType === 'TupleExpression')
          return n.components.map((x) => val(x, s));
        if (n.nodeType === 'Conditional') {
          const a = tuple(n.trueExpression, s),
            b = tuple(n.falseExpression, s);
          return Array.from({ length: Math.max(a.length, b.length) }, (_, i) =>
            merge(a[i], b[i]),
          );
        }
        if (n.nodeType === 'IndexAccess') {
          const i = index(n.indexExpression);
          return [
            val(n.baseExpression, s)
              .filter(
                (x) =>
                  !x.index || x.index === '*' || i === '*' || x.index === i,
              )
              .map((x) => ({
                ...x,
                index: undefined,
                element: true,
                trace: [...x.trace, step('read-index', n, unit.text(n))],
              })),
          ];
        }
        if (n.nodeType === 'MemberAccess') return [val(n.expression, s)];
        if (n.nodeType === 'FunctionCall') {
          const e = callable(n),
            target = functions.get(ref(e))?.f;
          const argv = n.arguments.map((x) => val(x, s));
          if (n.kind === 'typeConversion') return [argv[0] || []];
          const type = e.typeDescriptions?.typeIdentifier || '';
          if (target && type.startsWith('t_function_internal')) {
            if (
              e.nodeType === 'MemberAccess' &&
              target.parameters.parameters.length === argv.length + 1
            )
              argv.unshift(val(e.expression, s));
            return link(n, target, argv, s);
          }
          if (
            e.nodeType !== 'MemberAccess' ||
            !type.startsWith('t_function_external')
          )
            return [];
          const recv = val(e.expression, s);
          const method = defs.get(ref(e));
          if (
            method &&
            !['pure', 'view'].includes(method.stateMutability) &&
            !method.constant
          )
            argv.forEach((value, i) =>
              emit(value, n, 'external-argument', chain, i),
            );
          const replies = recv
            .filter((x) => x.last || !s.gates.has(x.source))
            .map((x) => ({
              ...x,
              first: x.first || n.id,
              last: n.id,
              trace: [...x.trace, step('query', n, e.memberName)],
            }));
          return (method?.returnParameters?.parameters || []).map(
            () => replies,
          );
        }
        if (n.nodeType === 'Assignment') {
          const vals = tuple(n.rightHandSide, s);
          write(n.leftHandSide, vals, s, n);
          return vals;
        }
        return [merge(...nodes(n).map((x) => val(x, s))).filter((x) => x.last)];
      }
      function write(lhs, vs, s, site) {
        if (!lhs) return;
        if (lhs.nodeType === 'TupleExpression') {
          lhs.components.forEach((x, i) => write(x, [vs[i] || []], s, site));
          return;
        }
        const base = exprBase(lhs),
          id = ref(base),
          value = merge(...vs);
        if (defs.get(id)?.stateVariable) {
          emit(value, site, 'storage-value', chain);
          if (s.success.length) emit(s.success, site, 'success-write', chain);
        } else if (lhs.nodeType === 'Identifier') s.env.set(id, value);
        else if (lhs.nodeType === 'IndexAccess') {
          const i = index(lhs.indexExpression),
            prior = s.env.get(id) || [];
          s.env.set(
            id,
            merge(
              prior.filter((x) => i === '*' || x.index !== i),
              stamped(value, step('write-index', lhs, unit.text(lhs))).map(
                (x) => ({ ...x, index: i }),
              ),
            ),
          );
        }
      }
      function gate(n, s) {
        if (!n) return;
        if (n.operator === '&&') {
          gate(n.leftExpression, s);
          gate(n.rightExpression, s);
          return;
        }
        let a;
        if (
          n.nodeType === 'IndexAccess' &&
          defs.get(ref(n.baseExpression))?.stateVariable
        )
          a = n.indexExpression;
        if (n.operator === '==')
          for (const [x, y] of [
            [n.leftExpression, n.rightExpression],
            [n.rightExpression, n.leftExpression],
          ])
            if (defs.get(ref(y))?.stateVariable && addressLike(y)) a = x;
        if (
          a?.kind === 'typeConversion' &&
          a.arguments.length === 1 &&
          addressLike(a) &&
          addressLike(a.arguments[0])
        )
          a = a.arguments[0];
        if (a?.nodeType === 'Identifier' || sender(a)) {
          const v = val(a, s);
          if (
            v.length === 1 &&
            !v[0].last &&
            !v[0].element &&
            v[0].index === undefined &&
            !scalar(a).includes('[')
          )
            s.gates.add(v[0].source);
        }
      }
      function combine(s, states) {
        if (!states.length) return false;
        for (const k of new Set(states.flatMap((x) => [...x.env.keys()])))
          s.env.set(k, merge(...states.map((x) => x.env.get(k))));
        s.gates = new Set(
          [...states[0].gates].filter((x) =>
            states.every((y) => y.gates.has(x)),
          ),
        );
        return true;
      }
      function visit(n, s) {
        if (!n) return true;
        switch (n.nodeType) {
          case 'Block':
          case 'UncheckedBlock':
            for (const x of n.statements) if (!visit(x, s)) return false;
            return true;
          case 'Return': {
            returns.push(
              n.expression
                ? tuple(n.expression, s)
                : rps.map((p) => s.env.get(p.id) || []),
            );
            return false;
          }
          case 'Throw':
          case 'RevertStatement':
            return false;
          case 'IfStatement': {
            val(n.condition, s);
            const yes = fork(s),
              no = fork(s);
            gate(n.condition, yes);
            return combine(
              s,
              [
                [n.trueBody, yes],
                [n.falseBody, no],
              ]
                .filter(([b, t]) => visit(b, t))
                .map((x) => x[1]),
            );
          }
          case 'WhileStatement':
          case 'ForStatement':
          case 'DoWhileStatement': {
            visit(n.initializationExpression, s);
            val(n.condition, s);
            const b = fork(s);
            if (visit(n.body, b)) {
              visit(n.loopExpression, b);
              combine(s, [fork(s), b]);
            }
            return true;
          }
          case 'TryStatement': {
            const op = n.externalCall,
              e = callable(op),
              recv = val(e.expression, s);
            const success = recv
              .filter((x) => x.last || !s.gates.has(x.source))
              .map((x) => ({
                ...x,
                first: x.first || op.id,
                last: op.id,
                trace: [...x.trace, step('try-success', op, e.memberName)],
              }));
            const arms = [];
            for (const [i, cl] of n.clauses.entries()) {
              const b = fork(s);
              if (i === 0) b.success = merge(b.success, success);
              if (visit(cl.block, b)) arms.push(b);
            }
            return combine(s, arms);
          }
          case 'VariableDeclarationStatement': {
            const vs = tuple(n.initialValue, s);
            n.declarations.forEach((d, i) => {
              if (d) s.env.set(d.id, vs[i] || []);
            });
            return true;
          }
          case 'ExpressionStatement': {
            const e = n.expression;
            if (
              e.nodeType === 'FunctionCall' &&
              ['require', 'assert'].includes(e.expression.name)
            )
              gate(e.arguments[0], s);
            if (e.nodeType === 'FunctionCall' && e.expression.name === 'revert')
              return false;
            val(e, s);
            return true;
          }
          case 'PlaceholderStatement':
            if (onBody) onBody(s.gates, s.success);
            return true;
          default:
            return true;
        }
      }
      const state = { env, gates: new Set(guards), success: successContext };
      // Solidity executes the next modifier/body at the placeholder in the current one.
      function wrapped(i, gates, success) {
        const m = f.modifiers?.[i];
        if (!m) {
          const local = { ...state, gates: new Set(gates), success };
          if (visit(f.body, local))
            returns.push(rps.map((p) => local.env.get(p.id) || []));
          return;
        }
        const target = functions.get(ref(m.modifierName))?.f;
        const here = { ...state, gates, success };
        if (target)
          link(
            m,
            target,
            (m.arguments || []).map((a) => val(a, here)),
            here,
            'modifier',
            (g, ok) => wrapped(i + 1, g, ok),
          );
        else wrapped(i + 1, gates, success);
      }
      wrapped(0, state.gates, successContext);
      return rps.map((_, i) => merge(...returns.map((v) => v[i])));
    }
    invoke(
      root,
      root.parameters.parameters.map((p) =>
        addressLike(p)
          ? [{ source: p.name, trace: [step('source', p, p.name)] }]
          : [],
      ),
      [],
      [],
      new Set(),
      [],
    );
    if (hits.size)
      entries.push({
        idSource: unit.text(root),
        contract: c.name,
        entry: root.name,
        line: at(root),
        traces: [...hits.values()],
      });
  }
  return { stats, entries };
}
module.exports = { analyze };
