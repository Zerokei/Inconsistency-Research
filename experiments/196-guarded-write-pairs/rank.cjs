// Inputs are a neutral Solidity directory and the matching experiment 176 source-only ranking.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {indexSources, callerContext, summarize, params, norm} = require('../146-chiral-path-retrieval/graph.cjs');

const [folder, baseline] = process.argv.slice(2);
const read = file => JSON.parse(fs.readFileSync(file));
const units = read(path.join(folder, 'units.json')).map(unit => {
  const bytes = fs.readFileSync(path.join(folder, unit.path));
  assert.equal(createHash('sha256').update(bytes).digest('hex'), unit.sha256);
  return {...unit, text:bytes.toString()};
});
const {views, unresolved} = parseSources(units);
assert.deepEqual(unresolved, []);
const index = indexSources(views);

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

function compare(a, b) {
  return b.binding - a.binding || b.commonLeaves - a.commonLeaves || a.oldRank - b.oldRank;
}
function rank(contract) {
  const root = index.roots.find(c => c.node.name === contract.contract && c.loc.path === contract.unit &&
    c.loc.startLine === contract.start);
  assert.ok(root);
  const ctx = callerContext(root, index);
  const infos = contract.entries.map(e => {
    const method = ctx.entries.get(e.signature);
    assert.equal(method.loc.startLine, e.line);
    return summary(ctx, method);
  });
  const ranked = [];
  contract.candidates.forEach(({i,j}, pos) => {
    const directions = [];
    for (const [target,reference] of [[i,j],[j,i]]) {
      const a = infos[target], b = infos[reference];
      const evidence = b.guards.filter(g => a.writtenCells.has(g.cell) &&
        (!g.authority || a.cells.has(g.authority)) &&
        !a.guards.some(other => other.predicate === g.predicate && other.cell === g.cell));
      if (evidence.length) directions.push({a:contract.entries[target].signature,
        b:contract.entries[reference].signature,evidence});
    }
    if (directions.length) ranked.push({oldRank:pos+1,
      binding:Number(directions.some(d => d.evidence.some(g => g.kind === 'binding'))),
      commonLeaves:[...infos[i].leaves].filter(f => infos[j].leaves.has(f)).length, directions});
  });
  return {contract:contract.contract,baselinePairs:contract.candidates.length,ranked:ranked.sort(compare)};
}
console.log(JSON.stringify(read(baseline).contracts.map(rank),null,2));
