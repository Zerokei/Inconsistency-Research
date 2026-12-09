const {walk, callable, span, sha} = require('./73-ast.cjs');

function isMutableEntry(fn, owner) {
  return fn.nodeType === 'FunctionDefinition' && ['external', 'public'].includes(fn.visibility)
    && !fn.isConstructor && fn.kind !== 'constructor'
    && !(fn.kind == null && fn.name === owner)
    && !fn.constant && !['pure', 'view'].includes(fn.stateMutability);
}

function localCall(node) {
  if (node.nodeType === 'ModifierInvocation')
    return {target:node.modifierName, kind:'ModifierDefinition', args:node.arguments || []};
  if (node.nodeType !== 'FunctionCall') return null;
  const target = callable(node);
  if (target.nodeType !== 'Identifier' &&
      !(target.nodeType === 'MemberAccess' && target.expression.name === 'this')) return null;
  return {target, kind:'FunctionDefinition', args:node.arguments};
}

function candidateEdges(nodes, typed) {
  const edges = new Map();
  for (const fn of nodes) {
    const children = new Set();
    for (const root of [fn.body, ...(fn.modifiers || [])]) {
      for (const node of walk(root)) {
        const call = localCall(node);
        if (!call) continue;
        if (typed) {
          children.add(call.target.referencedDeclaration);
        } else {
          // A syntax-only name/arity match may be shadowed or overloaded.
          // Keep these paths exclusively in the unresolved review list.
          const name = call.target.memberName || call.target.name || call.target.namePath;
          for (const other of nodes)
            if (other.name === name && other.nodeType === call.kind &&
                other.parameters.parameters.length === call.args.length) children.add(other.id);
        }
      }
    }
    edges.set(fn.id, children);
  }
  return edges;
}

function scanContract(view, contract, scopedEntries=false) {
  const definitions = contract.nodes.filter(n =>
    ['FunctionDefinition','ModifierDefinition'].includes(n.nodeType) && n.body);
  const entries = definitions.filter(n => isMutableEntry(n, contract.name) && (!scopedEntries || view.production(n)));
  const edges = candidateEdges(definitions, view.mode === 'typed');
  const parents = new Map();
  const entryIds = new Set(entries.map(n => n.id));
  for (const parent of entries) {
    const pending = [...edges.get(parent.id)];
    const seen = new Set([parent.id]);
    while (pending.length) {
      const id = pending.pop();
      if (!edges.has(id) || seen.has(id)) continue;
      seen.add(id);
      if (entryIds.has(id)) {
        if (!parents.has(id)) parents.set(id, []);
        parents.get(id).push({name:parent.name, line:view.location(parent).startLine, src:parent.src.split(':').slice(0,2).join(':')});
      }
      for (const child of edges.get(id)) pending.push(child);
    }
  }
  const candidates = [];
  for (const fn of entries) {
    if (!parents.has(fn.id)) continue;
    const [start,end] = span(fn);
    candidates.push({name:fn.name, line:view.location(fn).startLine, body_sha256:sha(view.raw.subarray(start,end)),
      parents:parents.get(fn.id)});
  }
  return {name:contract.name, line:view.location(contract).startLine, mutable_entries:entries.length, candidates};
}

module.exports={scanContract,isMutableEntry,localCall};
