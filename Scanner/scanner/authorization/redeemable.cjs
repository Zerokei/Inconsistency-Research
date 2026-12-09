'use strict';
const {walk,span} = require('../rules/73-ast.cjs');
const model = require('../rules/218-model.cjs');

// Summarize actual code of source-created fields. A statically typed receiver
// alone does not identify the implementation that will execute.
function summarize(units, index, entries, rows, irFor) {
  const created = new Map(), creationSites = new Map(), unsafe = new Set();
  function record(field, expr, constructor, owner) {
    if (!field?.stateVariable || !model.type(field).startsWith('contract ')) return;
    const create = expr?.nodeType === 'FunctionCall' && expr.expression;
    const child = create?.nodeType === 'NewExpression' &&
      index.declarations.get(create.typeName.referencedDeclaration ?? create.typeName.pathNode?.referencedDeclaration);
    if (!constructor || !child || index.owners.get(field.id)!==owner || created.has(field.id)) {
      unsafe.add(field.id);
    } else {
      created.set(field.id,child);
      const unit=index.source(expr);
      creationSites.set(field.id,[unit.path,unit.location(expr).startLine,...span(expr)]);
    }
  }
  for (const owner of index.contracts) for (const node of owner.nodes) {
    if (node.stateVariable && node.value) record(node,node.value,true,owner);
    for (const op of walk(node.body)) {
      if (op.nodeType === 'Assignment') {
        const direct = (node.kind === 'constructor' || node.isConstructor) &&
          node.body.statements.some(s => s.expression === op) && op.operator === '=';
        for (const lhs of walk(op.leftHandSide)) record(index.declarations.get(lhs.referencedDeclaration),op.rightHandSide,direct && lhs === op.leftHandSide,owner);
      } else if (op.nodeType === 'UnaryOperation' && op.operator === 'delete') {
        for (const lhs of walk(op.subExpression)) record(index.declarations.get(lhs.referencedDeclaration),null,false,owner);
      }
    }
  }
  const methods = {}, reads = {}, summarized = new Map();
  const hostSafety = new Map();
  for (const [i,row] of rows.entries()) {
    if (!row.ir) continue;
    const host = entries[i].host;
    // Unmodelled storage writes and delegated execution can replace the receiver.
    if (!hostSafety.has(host)) hostSafety.set(host, !index.bases(host).some(c => [...walk(c)].some(n =>
      n.nodeType === 'InlineAssembly' || ['delegatecall','callcode'].includes(n.memberName))));
    if (!hostSafety.get(host)) continue;
    for (const e of row.ir.effects) {
      if (e.k !== 'external_call' || e.conditional || e.caught) continue;
      const val = row.ir.values[e.target], child = created.get(val?.d);
      if (!child || unsafe.has(val.d) || val.k !== 'state_read' || !index.bases(host).includes(index.owners.get(val.d))) continue;
      const frame = row.ir.frames[e.f], fn = index.method(child,frame.n);
      if (!fn?.body || !frame.def) continue;
      const unit = index.source(fn);
      if (unit.path !== frame.def[0] || span(fn)[0] !== frame.def[3]) continue;
      const key = [val.d,frame.n].join('/');
      methods[key] = {file:index.source(child).path,host:child.name,definition:frame.def,creation:creationSites.get(val.d)};
      if (fn.stateMutability !== 'view' || !fn.parameters.parameters.some(p=>model.type(p)==='address') ||
          !/^uint\d*$/.test(model.type(fn.returnParameters?.parameters?.[0])) ||
          fn.returnParameters.parameters.length !== 1) continue;
      const implementation = [child.id,fn.id].join('/');
      if (!summarized.has(implementation)) {
        const row={host:child,fn,u:index.source(child),decl:index.owners.get(fn.id)};
        try { summarized.set(implementation,irFor(units,row)); }
        catch { summarized.set(implementation,null); }
      }
      if (summarized.get(implementation)) reads[key] = summarized.get(implementation);
    }
  }
  return {methods,reads};
}
module.exports = {summarize};
