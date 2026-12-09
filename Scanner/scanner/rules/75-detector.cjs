'use strict';
const { sha, nodes: children } = require('./73-ast.cjs');
const nameOf = (node) => node?.name ?? node?.namePath ?? '';
const typeName = (node) => node?.typeDescriptions?.typeString || '';
const { lifecycleIndex, assemblyGate } = require('./75-evidence.cjs');
const { boundaryPaths } = require('./75-frames.cjs');

const NO_GUARD = { must: [], some: [] },
  unique = (x) => [...new Set(x)];
function conjoinGuards(x, y) {
  return {
    must: unique([...x.must, ...y.must]),
    some: unique([...x.some, ...y.some]),
    sites: { ...x.sites, ...y.sites },
  };
}
function alternative(x, y) {
  return {
    must: x.must.filter((i) => y.must.includes(i)),
    some: unique([...x.some, ...y.some]),
    sites: { ...x.sites, ...y.sites },
  };
}
function pair(a, b) {
  return a && b && a !== '?' && b !== '?' && a !== b ? [a, b].sort().join('~') : '';
}
function equalityFact(a, b) {
  const k = pair(a, b);
  return k ? { must: [k], some: [k] } : NO_GUARD;
}
function sub(v, args) {
  if (v?.startsWith('members:')) {
    const [kind, slot, ...keys] = v.split(':');
    return [kind, slot, ...keys.map((x) => sub(x, args))].join(':');
  }
  return v && /^p\d+$/.test(v) ? args[Number(v.slice(1))] || '?' : v;
}
function bindGuardArguments(g, args) {
  const key = (k) => {
    const [a, b] = k.split('~');
    return pair(sub(a, args), sub(b, args));
  };
  const apply = (xs) => unique(xs.map(key).filter(Boolean));
  const sites = {};
  for (const [k, site] of Object.entries(g.sites || {})) {
    const next = key(k);
    if (next) sites[next] = site;
  }
  return { must: apply(g.must), some: apply(g.some), sites };
}
const compatible = (a, b) =>
  a.project === b.project &&
  (a === b ||
    a.cases.some((s) => b.cases.includes(s)) ||
    a.revisions.some((s) => b.revisions.includes(s)));
function originalState(key, dirty) {
  return (
    !dirty.has('*') &&
    key
      .split('~')
      .every((value) => !dirty.has(value.startsWith('members:') ? value.split(':')[1] : value))
  );
}
function analyzeProject(units, extension = null, effectiveHosts = null) {
  const contracts = [],
    byName = new Map(),
    slots = new Map(),
    methods = [];
  const reg = (map, k, v) => {
    const xs = map.get(k) || [];
    xs.push(v);
    map.set(k, xs);
  };
  const buildDeclarations = new Map();
  for (const u of units) {
    if (effectiveHosts && u.typed) {
      if (!buildDeclarations.has(u.references)) buildDeclarations.set(u.references, new Map());
      u.ids = buildDeclarations.get(u.references);
    } else u.ids = new Map();
    for (const n of u.tree?.nodes || []) {
      if (n.nodeType !== 'ContractDefinition') continue;
      const c = { u, n, decl: new Map(), methods: [], bases: [], k: u.sha + ':' + n.id };
      contracts.push(c);
      reg(byName, n.name, c);
      u.ids.set(n.id, c);
    }
  }
  for (const c of contracts) {
    for (const b of c.n.baseContracts || []) {
      const ref = b.baseName?.referencedDeclaration;
      let v = c.u.ids.get(ref);
      if (!v) {
        const candidates = byName.get(nameOf(b.baseName).split('.').at(-1)) || [];
        const local = candidates.filter((x) => x.u === c.u),
          other = candidates.filter((x) => compatible(x.u, c.u));
        const hits = local.length ? local : other;
        if (hits.length === 1) v = hits[0];
      }
      if (v) c.bases.push(v);
    }
    for (const n of c.n.nodes || []) {
      if (n.nodeType === 'VariableDeclaration' && n.stateVariable) {
        const tn = n.typeName,
          nom = tn?.name || tn?.namePath || nameOf(tn?.pathNode);
        const typ = typeName(n);
        const eligible =
          !n.constant &&
          n.mutability !== 'immutable' &&
          ((tn?.nodeType === 'ElementaryTypeName' && /^address(\s+payable)?$/.test(nom)) ||
            /^address(\s+payable)?$|^contract /.test(typ) ||
            (tn?.nodeType === 'UserDefinedTypeName' && byName.has((nom || '').split('.').at(-1))));
        const v = { c, n, token: 's' + slots.size, eligible: !!eligible };
        slots.set(v.token, v);
        c.decl.set(n.name, v);
        c.u.ids.set(n.id, v);
      } else if (['FunctionDefinition', 'ModifierDefinition'].includes(n.nodeType)) {
        const m = {
          c,
          u: c.u,
          n,
          k: c.u.sha + ':' + n.id,
          i: methods.length,
          params: n.parameters?.parameters || [],
          fn: n.nodeType === 'FunctionDefinition',
          name: n.name || n.kind || '<default>',
        };
        methods.push(m);
        c.methods.push(m);
        c.u.ids.set(n.id, m);
      }
    }
  }
  function chain(c, seen = new Set()) {
    if (c.line) return c.line;
    if (seen.has(c)) return [];
    seen.add(c);
    const out = [c];
    for (const b of c.bases.slice().reverse()) out.push(...chain(b, new Set(seen)));
    return (c.line = [...new Set(out)]);
  }
  for (const c of contracts) chain(c);
  // Resolve declaration identities only within compatible frozen source bundles.
  function resolveClass(m, node) {
    if (!node) return null;
    const direct = m.u.ids.get(node.referencedDeclaration ?? node.pathNode?.referencedDeclaration);
    if (direct?.decl) return direct;
    const label = (node.namePath || node.pathNode?.name || node.name || '').split('.').at(-1);
    const same = (byName.get(label) || []).filter((x) => compatible(m.u, x.u));
    const local = same.filter((x) => x.u === m.u);
    const options = local.length ? local : same;
    return options.length === 1 ? options[0] : null;
  }
  function receiverClass(m, node) {
    if (nameOf(node) === 'this') return m.c;
    if (node?.nodeType === 'FunctionCall')
      return resolveClass(m, node.expression?.typeName || node.expression);
    const declaration = m.u.ids.get(node?.referencedDeclaration);
    if (declaration?.n?.typeName) return resolveClass(m, declaration.n.typeName);
    const named = m.params.find((p) => p.name === nameOf(node));
    if (named) return resolveClass(m, named.typeName);
    const label = /^contract ([\w.]+)/.exec(typeName(node))?.[1];
    return label ? resolveClass(m, { name: label }) : null;
  }
  function externalTarget(m, head, arity) {
    const receiver = receiverClass(m, head.expression),
      exact = m.u.ids.get(head.referencedDeclaration);
    if (!receiver) return null;
    if (exact?.fn && exact.n.body && receiver.line.includes(exact.c)) return exact;
    for (const c of receiver.line) {
      const choices = c.methods.filter(
        (f) => f.fn && f.name === head.memberName && f.params.length === arity
      );
      if (choices.length) return choices.length === 1 && choices[0].n.body ? choices[0] : null;
    }
    return null;
  }
  function resolveLocalMethod(m, expr, arity, mod = false) {
    if (
      !expr ||
      !['Identifier', 'IdentifierPath', 'MemberAccess', 'UserDefinedTypeName'].includes(
        expr.nodeType
      )
    )
      return null;
    const isSuper = expr.nodeType === 'MemberAccess' && nameOf(expr.expression) === 'super';
    const qualified =
      expr.nodeType === 'MemberAccess' && expr.expression?.nodeType === 'Identifier'
        ? resolveClass(m, expr.expression)
        : null;
    const baseCall = qualified && m.c.line.includes(qualified);
    if (expr.nodeType === 'MemberAccess' && !isSuper && !baseCall) return null;
    const typed = m.u.ids.get(expr.referencedDeclaration);
    const ordinary = (x) =>
      mod ||
      (!x.n.isConstructor &&
        !['constructor', 'fallback', 'receive'].includes(x.n.kind) &&
        !!x.n.name);
    if (typed?.params && typed.fn !== mod && ordinary(typed)) return typed;
    const name = expr.memberName || nameOf(expr);
    if (!name) return null;
    if (typed && !typed.params) return null;
    for (const c of baseCall ? qualified.line : isSuper ? m.c.line.slice(1) : m.c.line) {
      const hits = c.methods.filter(
        (x) => x.fn !== mod && ordinary(x) && x.n.name === name && x.params.length === arity
      );
      if (hits.length) return hits.length === 1 ? hits[0] : null;
    }
    return null;
  }
  function lookup(m, n, env) {
    if (n?.nodeType !== 'Identifier' && n?.nodeType !== 'IdentifierPath') return null;
    const ref = n.referencedDeclaration;
    if (typeof ref === 'number' && ref >= 0) {
      const v = m.u.ids.get(ref);
      if (v?.token) return v;
      return null;
    }
    const name = nameOf(n);
    if (env.has(name)) return null;
    for (const c of m.c.line) {
      const v = c.decl.get(name);
      if (v) return v;
    }
    return null;
  }
  const formalBindings = (m) =>
    new Map(m.params.map((p, i) => [p.name, 'p' + i]).filter((x) => x[0]));
  function returnExpression(f) {
    if (!f?.n.body || f.n.modifiers?.length) return null;
    const ss = f.n.body.statements || [];
    if (ss.length === 1 && ss[0].nodeType === 'Return') return ss[0].expression;
    return null;
  }
  function isCast(m, e) {
    if (e?.nodeType === 'ElementaryTypeNameExpression')
      return ['address', 'address payable', 'payable', 'bytes20', 'uint160'].includes(
        e.typeName?.name || e.typeName
      );
    if (
      e?.nodeType === 'Identifier' &&
      resolveClass(m, e) &&
      !m.u.ids.get(e.referencedDeclaration)?.params
    )
      return true;
    return /^type\((?:contract |address\b|bytes20\b|uint160\b)/.test(typeName(e));
  }
  function symbolicValue(m, n, env, depth = 0) {
    if (!n || depth > 7) return '?';
    if (n.nodeType === 'Identifier' || n.nodeType === 'IdentifierPath') {
      if (nameOf(n) === 'this') return 'self';
      if (env.has(nameOf(n))) return env.get(nameOf(n));
      const v = lookup(m, n, env);
      return v?.eligible ? v.token : v?.n.constant ? 'fixed' + v.token : '?';
    }
    if (
      n.nodeType === 'MemberAccess' &&
      nameOf(n.expression) === 'msg' &&
      n.memberName === 'sender'
    )
      return 'c';
    if (n.nodeType === 'Literal') {
      const v = (n.value ?? '').replace(/_/g, '');
      if (/^(?:0+|0x0+)$/i.test(v)) return 'z';
      return /^\d+$/.test(v) ? 'fixed' + v : '?';
    }
    if (n.nodeType === 'TupleExpression' && n.components?.length === 1)
      return symbolicValue(m, n.components[0], env, depth + 1);
    if (n.nodeType === 'FunctionCall') {
      const head =
        n.expression?.nodeType === 'FunctionCallOptions' ? n.expression.expression : n.expression;
      if (head?.nodeType === 'NewExpression' && resolveClass(m, head.typeName))
        return 'fresh' + m.i + '_' + n.id;
      if (
        (isCast(m, n.expression) || nameOf(n.expression) === 'payable') &&
        n.arguments?.length === 1
      )
        return symbolicValue(m, n.arguments[0], env, depth + 1);
      const f = resolveLocalMethod(m, n.expression, n.arguments.length),
        r = returnExpression(f);
      if (r) {
        const args = n.arguments.map((a) => symbolicValue(m, a, env, depth + 1));
        return sub(symbolicValue(f, r, formalBindings(f), depth + 1), args);
      }
    }
    return '?';
  }
  function memberFact(m, n, env) {
    if (n?.nodeType !== 'IndexAccess') return null;
    const account = symbolicValue(m, n.indexExpression, env),
      keys = [];
    let root = n.baseExpression;
    while (root?.nodeType === 'MemberAccess' || root?.nodeType === 'IndexAccess') {
      if (root.nodeType === 'MemberAccess') {
        keys.unshift('field' + root.memberName);
        root = root.expression;
      } else {
        keys.unshift(symbolicValue(m, root.indexExpression, env));
        root = root.baseExpression;
      }
    }
    const slot = lookup(m, root, env);
    if (slot?.n.typeName?.nodeType !== 'Mapping' || account === '?') return null;
    return equalityFact(account, ['members', slot.token, ...keys].join(':'));
  }
  function conditionFacts(m, n, env, want = true, depth = 0) {
    if (!n || depth > 7) return NO_GUARD;
    if (want && n.nodeType === 'IndexAccess') return memberFact(m, n, env) || NO_GUARD;
    if (n.nodeType === 'UnaryOperation' && n.operator === '!')
      return conditionFacts(m, n.subExpression, env, !want, depth + 1);
    if (n.nodeType === 'TupleExpression' && n.components?.length === 1)
      return conditionFacts(m, n.components[0], env, want, depth + 1);
    if (n.nodeType === 'BinaryOperation') {
      const op = n.operator;
      if ((op === '==' && want) || (op === '!=' && !want))
        for (const [left, right] of [
          [n.leftExpression, n.rightExpression],
          [n.rightExpression, n.leftExpression],
        ]) {
          if (right?.nodeType === 'Literal' && ['1', 'true'].includes(right.value)) {
            const fact = memberFact(m, left, env);
            if (fact) return fact;
          }
        }
      if (op === '==' || op === '!=')
        return (op === '==') === want
          ? equalityFact(
              symbolicValue(m, n.leftExpression, env),
              symbolicValue(m, n.rightExpression, env)
            )
          : NO_GUARD;
      if (op === '&&' || op === '||') {
        const a = conditionFacts(m, n.leftExpression, env, want, depth + 1),
          b = conditionFacts(m, n.rightExpression, env, want, depth + 1);
        return (op === '&&') === want ? conjoinGuards(a, b) : alternative(a, b);
      }
    }
    if (n.nodeType === 'FunctionCall') {
      const f = resolveLocalMethod(m, n.expression, n.arguments.length),
        r = returnExpression(f);
      if (r)
        return bindGuardArguments(
          conditionFacts(f, r, formalBindings(f), want, depth + 1),
          n.arguments.map((a) => symbolicValue(m, a, env, depth + 1))
        );
    }
    return NO_GUARD;
  }
  const readOnly = (m) =>
    m.n.stateMutability === 'view' || m.n.stateMutability === 'pure' || m.n.constant === true;
  const isConstructor = (m) => m.n.kind === 'constructor' || m.n.isConstructor === true;
  const eligible = (m) =>
    m.fn &&
    m.n.body &&
    !readOnly(m) &&
    !isConstructor(m) &&
    ['public', 'external', 'default', undefined].includes(m.n.visibility) &&
    m.c.n.contractKind !== 'library';
  const external = (m) => eligible(m) && !m.u.added &&
    !(m.u.dependency_only || []).some(
      (r) => m.u.lineAt(m.n) >= r.start_line && m.u.lineAt(m.n) <= r.end_line
    );

  function isStd(m, n, name) {
    return (
      n?.nodeType === 'FunctionCall' &&
      n.expression?.nodeType === 'Identifier' &&
      nameOf(n.expression) === name &&
      !resolveLocalMethod(m, n.expression, n.arguments.length)
    );
  }
  const summaries = new Map(),
    building = new Set();
  const empty = {
    events: [],
    normal: NO_GUARD,
    placeholder: NO_GUARD,
    mayWrite: [],
    hasPlaceholder: false,
    recursive: false,
  };
  // Facts in must hold on every normal continuation. Facts in some only identify a possible protected use.
  function summarizeMethod(m) {
    if (summaries.has(m.i)) return summaries.get(m.i);
    if (building.has(m.i) || !m.n.body) return empty;
    building.add(m.i);
    const events = [],
      returns = [],
      placeholderGuards = [],
      knownWrites = new Set();
    function state(g, env, dirty) {
      return { g, env, dirty };
    }
    const copy = (q) => state(q.g, new Map(q.env), new Set(q.dirty));
    function checked(m, n, q, want) {
      const g = conditionFacts(m, n, q.env, want);
      const site = [m.u.sha, m.u.lineAt(n), m.name];
      return {
        must: g.must.filter((k) => originalState(k, q.dirty)),
        some: g.some,
        sites: Object.fromEntries(g.some.map((key) => [key, site])),
      };
    }
    function merge(a, b) {
      if (!a) return b;
      if (!b) return a;
      const env = new Map();
      for (const k of new Set([...a.env.keys(), ...b.env.keys()]))
        env.set(k, a.env.get(k) === b.env.get(k) ? a.env.get(k) : '?');
      return state(alternative(a.g, b.g), env, new Set([...a.dirty, ...b.dirty]));
    }
    function emit(q, kind, node, details = {}) {
      events.push({ kind, g: q.g, node, dirtyBefore: [...q.dirty], ...details });
    }
    function effectRoot(n, q) {
      while (['IndexAccess', 'IndexRangeAccess', 'MemberAccess'].includes(n?.nodeType))
        n = n.baseExpression || n.expression;
      if (n?.nodeType === 'TupleExpression')
        return n.components.map((x) => effectRoot(x, q)).some(Boolean);
      const storage = lookup(m, n, q.env);
      if (storage) {
        q.dirty.add(storage.token);
        knownWrites.add(storage.token);
      }
      return !!storage;
    }
    function visitExpr(n, q) {
      if (!n) return;
      if (extension && n.nodeType === 'Assignment' && n.operator === '=') {
        const event = extension.assignment(m, n, q.env, lookup, symbolicValue);
        if (event) emit(q, 'extension', n, event);
      }
      if (
        n.nodeType === 'Conditional' ||
        (n.nodeType === 'BinaryOperation' && ['&&', '||'].includes(n.operator))
      ) {
        const condition = n.condition || n.leftExpression;
        visitExpr(condition, q);
        const yes = copy(q),
          no = copy(q);
        yes.g = conjoinGuards(q.g, checked(m, condition, q, true));
        no.g = conjoinGuards(q.g, checked(m, condition, q, false));
        if (n.nodeType === 'Conditional') {
          visitExpr(n.trueExpression, yes);
          visitExpr(n.falseExpression, no);
        } else visitExpr(n.rightExpression, n.operator === '&&' ? yes : no);
        Object.assign(q, merge(yes, no));
        return;
      }
      if (n.nodeType === 'Assignment') {
        visitExpr(n.rightHandSide, q);
        const l = n.leftHandSide,
          v = lookup(m, l, q.env);
        if (l?.nodeType === 'TupleExpression') {
          const parts = l.components.map((item, i) => [
            item,
            symbolicValue(m, n.rightHandSide?.components?.[i], q.env),
          ]);
          for (const [item, value] of parts) {
            const storage = lookup(m, item, q.env);
            if (storage?.eligible) {
              emit(q, 'write', n, { role: storage.token, value });
              q.dirty.add(storage.token);
              knownWrites.add(storage.token);
            } else if (effectRoot(item, q)) emit(q, 'effect', n);
            else if (item?.nodeType === 'Identifier' && q.env.has(item.name))
              q.env.set(item.name, value);
          }
          return;
        }
        const value = n.operator === '=' ? symbolicValue(m, n.rightHandSide, q.env) : '?';
        if (v?.eligible) {
          emit(q, 'write', n, { role: v.token, value });
          q.dirty.add(v.token);
          knownWrites.add(v.token);
        } else if (effectRoot(l, q)) emit(q, 'effect', n);
        else if (l?.nodeType === 'Identifier' && q.env.has(l.name)) q.env.set(l.name, value);
        return;
      }
      if (n.nodeType === 'UnaryOperation' && ['delete', '++', '--'].includes(n.operator)) {
        const v = lookup(m, n.subExpression, q.env);
        if (v?.eligible) {
          emit(q, 'write', n, { role: v.token, value: n.operator === 'delete' ? 'z' : '?' });
          q.dirty.add(v.token);
          knownWrites.add(v.token);
        } else if (effectRoot(n.subExpression, q)) emit(q, 'effect', n);
        return;
      }
      if (n.nodeType === 'FunctionCall') {
        const head =
          n.expression?.nodeType === 'FunctionCallOptions' ? n.expression.expression : n.expression;
        if (head?.nodeType === 'MemberAccess') visitExpr(head.expression, q);
        if (n.expression?.nodeType === 'FunctionCallOptions')
          for (const option of n.expression.options || []) visitExpr(option, q);
        for (const a of n.arguments || []) visitExpr(a, q);
        const e = head;
        if (e?.nodeType === 'NewExpression') {
          const child = resolveClass(m, e.typeName);
          if (child)
            emit(q, 'create', n, {
              child,
              args: n.arguments.map((a) => symbolicValue(m, a, q.env)),
              receiver: symbolicValue(m, n, q.env),
            });
          return;
        }
        if (
          n.kind === 'typeConversion' ||
          e?.nodeType === 'ElementaryTypeNameExpression' ||
          isCast(m, e)
        )
          return;
        if (isStd(m, n, 'require') || isStd(m, n, 'assert')) {
          q.g = conjoinGuards(q.g, checked(m, n.arguments[0], q, true));
          return;
        }
        const f = resolveLocalMethod(m, e, n.arguments.length);
        if (f && f.n.body && f.fn && !readOnly(f)) {
          const args = n.arguments.map((a) => symbolicValue(m, a, q.env));
          emit(q, 'call', n, { to: f.i, args });
          const t = summarizeMethod(f);
          const ng = bindGuardArguments(t.normal, args);
          q.g = conjoinGuards(q.g, {
            ...ng,
            must: ng.must.filter((k) => originalState(k, q.dirty)),
          });
          for (const v of t.mayWrite) {
            q.dirty.add(v);
            knownWrites.add(v);
          }
        } else if (f && f.fn && f.n.body && readOnly(f)) {
          // A successful read-only call can establish a mandatory precondition by reverting.
          const ng = bindGuardArguments(
            summarizeMethod(f).normal,
            n.arguments.map((a) => symbolicValue(m, a, q.env))
          );
          q.g = conjoinGuards(q.g, {
            ...ng,
            must: ng.must.filter((k) => originalState(k, q.dirty)),
          });
        } else if (e?.nodeType === 'MemberAccess') {
          const typ = typeName(e),
            decl = m.u.ids.get(e.referencedDeclaration);
          if (nameOf(e.expression) !== 'super') {
            const target = externalTarget(m, e, n.arguments.length);
            if (target && !readOnly(target))
              emit(q, 'external', n, {
                to: target.i,
                args: n.arguments.map((a) => symbolicValue(m, a, q.env)),
                receiver: symbolicValue(m, e.expression, q.env),
              });
            else if (
              !target &&
              (receiverClass(m, e.expression) ||
                /\bexternal\b/.test(typ) ||
                ['call', 'delegatecall', 'callcode'].includes(e.memberName)) &&
              !/\b(view|pure)\b/.test(typ)
            )
              emit(q, 'unresolved', n);
          }
          if (
            !isCast(m, e) &&
            !/\b(view|pure)\b/.test(typ) &&
            (!decl?.params || !readOnly(decl)) &&
            ![
              'encode',
              'encodePacked',
              'decode',
              'encodeWithSelector',
              'encodeWithSignature',
              'encodeCall',
              'concat',
              'staticcall',
            ].includes(e.memberName)
          )
            emit(q, 'effect', n);
        } else if (['selfdestruct', 'suicide'].includes(nameOf(e))) emit(q, 'effect', n);
        return;
      }
      for (const child of children(n)) visitExpr(child, q);
    }
    function stmt(n, q) {
      if (!n || !q) return q;
      switch (n.nodeType) {
        case 'Block':
        case 'UncheckedBlock':
          for (const s of n.statements || []) {
            q = stmt(s, q);
            if (!q) break;
          }
          return q;
        case 'IfStatement': {
          visitExpr(n.condition, q);
          const a = copy(q),
            b = copy(q);
          a.g = conjoinGuards(q.g, checked(m, n.condition, q, true));
          b.g = conjoinGuards(q.g, checked(m, n.condition, q, false));
          return merge(stmt(n.trueBody, a), stmt(n.falseBody, b));
        }
        case 'VariableDeclarationStatement': {
          const val = symbolicValue(m, n.initialValue, q.env);
          visitExpr(n.initialValue, q);
          for (const d of n.declarations || [])
            if (d?.name) q.env.set(d.name, n.declarations.length === 1 ? val : '?');
          return q;
        }
        case 'ExpressionStatement':
          if (isStd(m, n.expression, 'revert')) return null;
          visitExpr(n.expression, q);
          return q;
        case 'RevertStatement':
        case 'Throw':
          return null;
        case 'Return':
          visitExpr(n.expression, q);
          returns.push(q.g);
          return null;
        case 'PlaceholderStatement':
          placeholderGuards.push(q.g);
          emit(q, 'placeholder', n);
          return q;
        case 'EmitStatement':
          visitExpr(n.eventCall, q);
          return q;
        case 'ForStatement':
        case 'WhileStatement':
        case 'DoWhileStatement': {
          if (n.initializationExpression) stmt(n.initializationExpression, q);
          const loop = copy(q);
          if (n.condition) loop.g = conjoinGuards(q.g, checked(m, n.condition, q, true));
          const end = stmt(n.body, loop);
          if (end && n.loopExpression) stmt(n.loopExpression, end);
          return merge(q, end);
        }
        case 'TryStatement': {
          visitExpr(n.externalCall, q);
          let out = null;
          for (const branch of n.clauses || []) out = merge(out, stmt(branch.block, copy(q)));
          return out || q;
        }
        case 'InlineAssembly': {
          const key = assemblyGate(m, n);
          if (key && !q.dirty.has('*')) q.g = conjoinGuards(q.g, equalityFact('c', key));
          else if (!key && /(?:\bsstore|\bdelegatecall)\s*\(/.test(m.u.text(n))) {
            q.dirty.add('*');
            knownWrites.add('*');
          }
          return q;
        }
        default:
          for (const child of children(n)) visitExpr(child, q);
          return q;
      }
    }
    let q = state(NO_GUARD, formalBindings(m), new Set());
    for (const inv of m.n.modifiers || []) {
      const mod = resolveLocalMethod(m, inv.modifierName, inv.arguments?.length || 0, true);
      if (!mod?.n.body) continue;
      const args = (inv.arguments || []).map((a) => symbolicValue(m, a, q.env)),
        mt = summarizeMethod(mod);
      emit(q, 'call', inv, { to: mod.i, args });
      if (!mt.hasPlaceholder) {
        q = null;
        break;
      }
      q.g = conjoinGuards(q.g, bindGuardArguments(mt.placeholder, args));
    }
    if (q) q = stmt(m.n.body, q);
    if (q) returns.push(q.g);
    const result = {
      events,
      ...(extension && { canReturn: returns.length > 0 }),
      normal: returns.length ? returns.reduce(alternative) : NO_GUARD,
      placeholder: placeholderGuards.length ? placeholderGuards.reduce(alternative) : NO_GUARD,
      hasPlaceholder: placeholderGuards.length > 0,
      mayWrite: [...knownWrites],
    };
    building.delete(m.i);
    summaries.set(m.i, result);
    return result;
  }
  for (const m of methods)
    if (m.n.body && !readOnly(m)) m.t = summarizeMethod(m);
    else m.t = empty;

  // First identify the permission consumer. Only then enumerate writes to the same slot on a compatible instance.
  const exposed = effectiveHosts?.(contracts);
  const roots = methods.flatMap(m => {
    if (!exposed || !m.u.typed) return external(m) ? [m] : [];
    if (!eligible(m)) return [];
    return (exposed.get(m.n) || []).map(host => host === m.c ? m : {...m, entryHost: host});
  });
  function productive(pred) {
    const set = new Set(methods.filter((m) => m.t.events.some(pred)).map((m) => m.i));
    let grew = true;
    while (grew) {
      grew = false;
      for (const m of methods)
        if (!set.has(m.i) && m.t.events.some((e) => e.kind === 'call' && set.has(e.to))) {
          set.add(m.i);
          grew = true;
        }
    }
    return set;
  }
  const productiveEffects = productive((e) =>
    ['effect', 'write', 'create', 'external'].includes(e.kind)
  );
  const uses = new Map();
  const useQueue = roots.map((m) => [m.i, m.params.map(() => '?'), m.entryHost || m.c]);
  const seenUses = new Set();
  function callerRoles(terms) {
    const out = [];
    for (const k of terms) {
      const [a, b] = k.split('~');
      if (a === 'c' && slots.get(b)?.eligible) out.push(b);
      if (b === 'c' && slots.get(a)?.eligible) out.push(a);
    }
    return unique(out);
  }
  for (let head = 0; head < useQueue.length; head++) {
    const [i, args, host] = useQueue[head],
      m = methods[i],
      key = host.k + '|' + i + ':' + args.join(',');
    if (!productiveEffects.has(i) || seenUses.has(key)) continue;
    seenUses.add(key);
    for (const e of m.t.events) {
      const isCall = e.kind === 'call' && productiveEffects.has(e.to);
      if (['effect', 'write', 'create', 'external'].includes(e.kind) || isCall) {
        const g = bindGuardArguments(e.g, args);
        for (const r of callerRoles(g.some)) {
          if (!uses.has(r)) uses.set(r, new Map());
          if (!uses.get(r).has(host))
            uses.get(r).set(host, {
              condition: g.sites[pair('c', r)] || null,
              effect: [m.u.sha, m.u.lineAt(e.node), m.name],
            });
        }
        if (isCall) useQueue.push([e.to, e.args.map((a) => sub(a, args)), host]);
      }
    }
  }
  function guardOnInstance(r, writerHost) {
    for (const [host, ref] of uses.get(r) || []) {
      if (exposed && host.u.typed && writerHost.u.typed) {
        if (host === writerHost) return ref;
      } else if (contracts.some((c) => c.line.includes(host) && c.line.includes(writerHost))) return ref;
    }
    return null;
  }
  const writes = productive((e) => e.kind === 'write' && uses.has(e.role)),
    observations = [];
  for (const root of roots.filter((m) => writes.has(m.i))) {
    const q = [[root.i, root.params.map((p, i) => 'p' + i), NO_GUARD, new Set()]],
      seen = new Set();
    for (let head = 0; head < q.length; head++) {
      const [i, args, pre, dirty] = q[head],
        m = methods[i];
      const key = [
        i,
        args.join(','),
        pre.must.slice().sort().join(','),
        pre.some.slice().sort().join(','),
        [...dirty].sort().join(','),
      ].join('|');
      if (seen.has(key)) continue;
      seen.add(key);
      for (const e of m.t.events) {
        if (e.kind !== 'write' && e.kind !== 'call') continue;
        const local = bindGuardArguments(e.g, args);
        const g = conjoinGuards(pre, {
          some: local.some,
          must: local.must.filter((k) => originalState(k, dirty)),
        });
        if (e.kind === 'call') {
          if (writes.has(e.to))
            q.push([
              e.to,
              e.args.map((x) => sub(x, args)),
              g,
              new Set([...dirty, ...e.dirtyBefore]),
            ]);
          continue;
        }
        if (!guardOnInstance(e.role, root.entryHost || root.c)) continue;
        const value = sub(e.value, args);
        observations.push({ root, m, ev: e, r: e.role, value, g });
      }
    }
  }
  function proves(g, a, b) {
    if (a === b) return true;
    if (g.must.includes(pair(a, b))) return true;
    const visited = new Set([a]),
      q = [a];
    for (let k = 0; k < q.length; k++)
      for (const eq of g.must) {
        const [x, y] = eq.split('~');
        const other = x === q[k] ? y : y === q[k] ? x : null;
        if (other && !visited.has(other)) {
          if (other === b) return true;
          visited.add(other);
          q.push(other);
        }
      }
    return false;
  }
  const handovers = new Set(),
    bySlot = new Map();
  for (const o of observations) {
    const xs = bySlot.get(o.r) || [];
    xs.push(o);
    bySlot.set(o.r, xs);
  }
  for (const o of observations) {
    if (o.value !== 'c') continue;
    for (const p of callerRoles(o.g.must)) {
      if (p === o.r) continue;
      const nominations = (bySlot.get(p) || []).filter((n) => n.value !== 'z');
      if (nominations.length && nominations.every((n) => proves(n.g, 'c', o.r)))
        handovers.add(o.r + '>' + p);
    }
  }
  const hits = [];
  const phaseOf = lifecycleIndex(methods, lookup, resolveLocalMethod);
  function extraGate(g) {
    const gates = g.must
      .filter((k) => k.split('~').includes('c'))
      .flatMap((k) => k.split('~').filter((x) => x !== 'c'));
    if (gates.includes('self')) return 'self_call_gate';
    if (gates.some((x) => x.startsWith('yul:'))) return 'fixed_slot_gate';
    if (
      gates.some(
        (x) =>
          x.startsWith('members:') &&
          x
            .split(':')
            .slice(2)
            .every((k) => /^(field|fixed|z$)/.test(k))
      )
    )
      return 'membership_gate';
    return null;
  }
  for (const o of observations) {
    if (o.value !== 'c' && !/^p\d+$/.test(o.value)) continue;
    const authorized = callerRoles(o.g.must);
    let status = 'review';
    if (proves(o.g, 'c', o.r)) status = 'incumbent';
    else if (o.value === 'c' && authorized.some((x) => handovers.has(o.r + '>' + x)))
      status = 'accept';
    else if (authorized.some((x) => handovers.has(x + '>' + o.r))) status = 'nominate';
    else if (proves(o.g, 'z', o.r)) status = 'empty';
    else if (authorized.length) {
      const weak = (gated) =>
        (bySlot.get(gated) || []).some(
          (x) =>
            (x.value === 'c' || /^p\d+$/.test(x.value)) &&
            !callerRoles(x.g.must).length &&
            !proves(x.g, 'z', x.r)
        );
      status = authorized.every(weak) ? 'open_upstream_gate' : 'other_address_gate';
    }
    const v = slots.get(o.r),
      m = o.root,
      w = o.m;
    if (status === 'review') status = extraGate(o.g) || status;
    const phase = phaseOf(m, w, o.ev.node, v);
    if (status === 'review' && phase?.kind === 'first_in_visible_instance')
      status = 'initial_configuration';
    hits.push(
      record(m, w, o.ev, v, status, guardOnInstance(o.r, m.entryHost || m.c), {
        phase,
        instance: 'entry',
        valueSource: o.value,
        guards: o.g.must,
      })
    );
  }
  function record(root, writer, event, role, status, use, extra) {
    return {
      entrySource: root.u.sha,
      entryLine: root.u.lineAt(root.n),
      entryName: root.name,
      entryContract: (root.entryHost || root.c).n.name,
      ...(root.entryHost && {declaringContract: root.c.n.name, entryHostLocation:
        [root.entryHost.u.sha, root.entryHost.u.lineAt(root.entryHost.n)]}),
      implementationHash: sha(root.u.text(root.n)),
      writeSource: writer.u.sha,
      writeLine: writer.u.lineAt(event.node),
      roleName: role.n.name,
      roleContract: role.c.n.name,
      roleDeclaration: [role.c.u.sha, role.c.u.lineAt(role.n)],
      status,
      guardUse: use,
      ...extra,
    };
  }
  function constructors(child, args) {
    const ordered = [],
      seen = new Set();
    function resolve(c, a) {
      if (seen.has(c)) return;
      seen.add(c);
      const own = c.methods.find(isConstructor);
      for (const base of c.bases) {
        const clause = c.n.baseContracts.find((b) => resolveClass({ u: c.u }, b.baseName) === base);
        const inv = own?.n.modifiers?.find((i) => resolveClass(own, i.modifierName) === base);
        const values = inv?.arguments || clause?.arguments || [];
        resolve(
          base,
          values.map((n) => (own ? sub(symbolicValue(own, n, formalBindings(own)), a) : '?'))
        );
      }
      if (own?.n.body) ordered.push({ method: own, args: a });
    }
    resolve(child, args);
    return ordered;
  }
  const boundaries = boundaryPaths({
    roots,
    methods,
    slots,
    uses,
    guardUse: guardOnInstance,
    constructors,
    phaseOf,
    record,
  });
  return {
    hits: [...hits, ...boundaries.hits],
    edges: boundaries.edges,
    incomplete: boundaries.incomplete,
    ...(extension && { extension: extension.finish({
      methods, roots, contracts, lookup, symbolicValue, formalBindings, resolveLocalMethod,
      sub, bindGuardArguments, conjoinGuards, originalState, proves,
    }) }),
  };
}

module.exports = { analyzeProject };
