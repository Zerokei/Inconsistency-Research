'use strict';

// Instances are symbolic addresses, scoped to this entry invocation. A fresh allocation
// has a distinct storage identity even if the creator uses the same contract type.
const OUTER = 'entry-caller',
  ENTRY = 'entry';
const controlled = (x) => x === OUTER || /^input\d+$/.test(x);
function bind(v, frame) {
  if (v === 'c') return frame.sender;
  if (v === 'self') return frame.instance;
  if (/^p\d+$/.test(v)) return frame.args[Number(v.slice(1))] || '?';
  if (/^s\d+$/.test(v)) return frame.instance + '.' + v;
  if (/^fresh\d+_/.test(v)) return 'new(' + frame.instance + ',' + v + ')';
  return v;
}
function edgeRef(m, e) {
  return [m.u.sha, m.u.lineAt(e.node)];
}
function boundaryPaths({ roots, methods, slots, uses, guardUse, constructors, phaseOf, record }) {
  const calls = new Map(),
    edges = new Map(),
    hits = [],
    incomplete = { depth: 0, unresolved: 0 };
  for (const method of methods) {
    const transitions = [];
    for (const e of method.t.events) {
      if (e.kind === 'unresolved') {
        incomplete.unresolved++;
        continue;
      }
      if (e.kind === 'create') {
        const ctors = constructors(e.child, e.args);
        edges.set(method.i + ':' + e.node.id, {
          kind: 'create',
          site: edgeRef(method, e),
          target: e.child.n.name,
          storage: 'fresh',
          constructors: ctors.map((c) => [c.method.u.sha, c.method.u.lineAt(c.method.n)]),
        });
        for (const ctor of ctors) transitions.push({ e, to: ctor.method, args: ctor.args });
      } else if (e.kind === 'call' || e.kind === 'external') {
        transitions.push({ e, to: methods[e.to], args: e.args });
      }
    }
    calls.set(method.i, transitions);
  }
  const writers = new Set(
    methods
      .filter((m) => m.t.events.some((e) => e.kind === 'write' && uses.has(e.role)))
      .map((m) => m.i)
  );
  let added = true;
  while (added) {
    added = false;
    for (const m of methods)
      if (!writers.has(m.i) && calls.get(m.i).some((t) => writers.has(t.to.i))) {
        writers.add(m.i);
        added = true;
      }
  }
  for (const root of roots.filter((m) => writers.has(m.i))) {
    const head = {
      method: root,
      host: root.entryHost || root.c,
      instance: ENTRY,
      sender: OUTER,
      args: root.params.map((_, i) => 'input' + i),
      trace: [],
      guards: [],
      constructing: [],
      conditional: false,
    };
    const queue = [head],
      seen = new Map();
    for (let i = 0; i < queue.length; i++) {
      const frame = queue[i],
        m = frame.method;
      const key = JSON.stringify([
        m.i,
        frame.host.k,
        frame.instance,
        frame.sender,
        frame.args,
        frame.guards,
        frame.constructing,
        frame.conditional,
        !!frame.trace.length,
      ]);
      if (seen.has(key) && seen.get(key) <= frame.trace.length) continue;
      seen.set(key, frame.trace.length);
      function gates(e) {
        return [
          ...new Set([
            ...frame.guards,
            ...e.g.must.map((k) =>
              k
                .split('~')
                .map((x) => bind(x, frame))
                .sort()
                .join('~')
            ),
          ]),
        ].sort();
      }
      if (frame.trace.length) {
        for (const e of m.t.events.filter((x) => x.kind === 'write' && uses.has(x.role))) {
          const origin = bind(e.value, frame),
            use = guardUse(e.role, frame.host);
          if (!controlled(origin) || !use) continue;
          const role = slots.get(e.role),
            requirements = gates(e),
            slot = frame.instance + '.' + e.role;
          const eq = (a, b) => requirements.includes([a, b].sort().join('~'));
          let status = 'review';
          if (frame.constructing.includes(frame.instance)) status = 'initial_configuration';
          else if (frame.conditional) status = 'conditional_receiver';
          else if (eq(slot, OUTER)) status = 'incumbent';
          else if (eq(slot, 'z')) status = 'empty';
          else if (
            requirements.some(
              (k) => k.split('~').includes(OUTER) && k.split('~').some((x) => /\.s\d+$/.test(x))
            )
          )
            status = 'other_address_gate';
          else if (
            requirements.some(
              (k) =>
                k.split('~').includes(frame.sender) &&
                k
                  .split('~')
                  .some(
                    (x) => /\.s\d+$/.test(x) || x.startsWith('members:') || x.startsWith('yul:')
                  )
            )
          )
            status = 'conditional_context';
          hits.push(
            record(root, m, e, role, status, use, {
              phase: phaseOf(root, m, e.node, role),
              instance: frame.instance,
              valueSource: origin,
              guards: requirements,
              trace: frame.trace,
            })
          );
        }
      }
      for (const { e, to, args } of calls.get(m.i)) {
        if (!writers.has(to.i)) continue;
        const bound = args.map((v) => bind(v, frame)),
          guards = gates(e);
        if (e.kind === 'call') {
          queue.push({ ...frame, method: to, args: bound, guards });
          continue;
        }
        if (frame.trace.length >= 4) {
          incomplete.depth++;
          continue;
        }
        const receiver = bind(e.receiver, frame);
        // The body of a virtual method or code at an input address requires a deployment binding.
        const assumed =
          e.kind === 'external' &&
          ((receiver !== frame.instance && !receiver.startsWith('new(')) || !!to.n.virtual);
        const instance = receiver === '?' ? 'unknown@' + m.i + '.' + e.node.id : receiver;
        if (e.kind === 'external' && frame.constructing.includes(instance)) continue;
        const constructing =
          e.kind === 'create' ? [...frame.constructing, instance] : frame.constructing;
        const trace = [
          ...frame.trace,
          {
            kind: e.kind,
            site: edgeRef(m, e),
            target: [to.u.sha, to.u.lineAt(to.n)],
            caller: frame.instance,
            storage: instance,
          },
        ];
        queue.push({
          method: to,
          host: e.child || to.c,
          instance,
          sender: frame.instance,
          args: bound,
          trace,
          guards,
          constructing,
          conditional: frame.conditional || assumed,
        });
      }
    }
  }
  return { hits, edges: [...edges.values()], incomplete };
}
module.exports = { boundaryPaths };
