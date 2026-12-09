const {summarize,params,norm}=require('./146-graph.cjs');
function lookup(node, aliases) {
  if (!node) return '';
  if (node.nodeType === 'Identifier') return aliases.get(node.name) || norm(node.name);
  if (node.nodeType === 'MemberAccess') {
    const base = lookup(node.expression, aliases);
    return base && base + '.' + norm(node.memberName);
  }
  if (node.nodeType === 'IndexAccess') {
    const base = lookup(node.baseExpression, aliases), key = lookup(node.indexExpression, aliases);
    return base && key && base + '[' + key + ']';
  }
  return '';
}

function summary(ctx, method) {
  const storage = new Map(ctx.chain.flatMap(c => [...c.fields].map(([name, decl]) =>
    [name, ctx.storageId + '/' + decl.key])));
  const writes = new Set(), writtenCells = new Set(), cells = new Set(), leaves = new Set();
  const {buckets} = summarize(ctx, method, new Map());
  let firstWrite = Infinity;
  for (const {f, at} of buckets) {
    for (const cell of f.cells) cells.add(cell);
    for (const field of f.write) {
      writes.add(field);
      firstWrite = Math.min(firstWrite, at);
      for (const cell of f.cells) {
        if (!cell.startsWith(field + '[') && !cell.startsWith(field + '.')) continue;
        writtenCells.add(cell);
        // Ignore member names inside index expressions (e.g. msg.sender).
        const tail = cell.slice(field.length).replace(/\[[^\]]*\]/g, '');
        if (tail.startsWith('.')) leaves.add(field + tail);
      }
    }
  }
  const guards = [];
  function record(cond, aliases) {
    if (!cond) return;
    const expr = node => lookup(node, aliases);
    if (cond.operator === '==') {
      const sides = [expr(cond.leftExpression), expr(cond.rightExpression)];
      for (const [record, authority] of [sides, sides.slice().reverse()]) {
        const member = record.lastIndexOf('.');
        if (member < 0 || !authority.includes('[msg.sender]')) continue;
        const cell = record.slice(0, member);
        if (writtenCells.has(cell) && cell.includes('['))
          guards.push({kind:'binding', predicate:record + '==' + authority, cell, authority});
      }
    }
    const indexTest = cond.nodeType === 'IndexAccess';
    const callTest = cond.nodeType === 'FunctionCall' && cond.arguments.length === 1 &&
      cond.expression.nodeType === 'MemberAccess';
    if (!indexTest && !callTest) return;
    const head = expr(indexTest ? cond.baseExpression : cond.expression);
    const key = expr(indexTest ? cond.indexExpression : cond.arguments[0]);
    if (!head || !key || ![...storage.values()].some(f => head === f || head.startsWith(f + '.'))) return;
    for (const field of writes) {
      const cell = field + '[' + key + ']';
      if (writtenCells.has(cell)) guards.push({kind:'key', predicate:head + '(' + key + ')', cell});
    }
  }
  function scan(body, aliases, limit) {
    for (const stmt of body.statements) {
      if (Number(stmt.src.split(':')[0]) >= limit || stmt.nodeType === 'PlaceholderStatement') break;
      if (stmt.nodeType === 'VariableDeclarationStatement' && stmt.declarations.length === 1 && stmt.declarations[0]) {
        aliases.set(stmt.declarations[0].name, lookup(stmt.initialValue, aliases));
      }
      const call = stmt.expression;
      if (call?.nodeType === 'FunctionCall' && ['require', '_require', 'assert'].includes(call.expression.name))
        record(call.arguments[0], aliases);
      if (stmt.nodeType === 'IfStatement' && !stmt.falseBody && stmt.condition.operator === '!') {
        const arm = stmt.trueBody;
        const rejection = arm.nodeType === 'Block' && arm.statements.length === 1 ? arm.statements[0] : arm;
        if (rejection.nodeType === 'RevertStatement' || rejection.expression?.expression?.name === 'revert')
          record(stmt.condition.subExpression, aliases);
      }
    }
  }
  const aliases = new Map(storage);
  for (const p of params(method.node)) aliases.set(p.name, norm(p.name));
  for (const mod of method.node.modifiers || []) {
    const args = mod.arguments || [], target = ctx.target(method, mod.modifierName, args.length, true);
    if (!target?.node.body) continue;
    const mapped = new Map(storage);
    params(target.node).forEach((p,i) => mapped.set(p.name, lookup(args[i], aliases)));
    scan(target.node.body, mapped, Infinity);
  }
  scan(method.node.body, aliases, firstWrite);
  return {writtenCells, cells, leaves, guards};
}

module.exports={summary};
