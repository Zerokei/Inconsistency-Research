'use strict';

const {walk, callable, span} = require('../73-smt-path-feasibility/ast.cjs');
const {runPlan} = require('../71-forwarding-census/v5/smt/v2/run.cjs');
const {compileContext, loadContexts} = require('../71-forwarding-census/v5/smt/v2/compile-context.cjs');
const pinned = loadContexts(require('../71-forwarding-census/v5/smt/v2/manifest.json'));
const {selected, scope} = runPlan();
const fs = require('node:fs');
const requested = new Set(JSON.parse(fs.readFileSync(0, 'utf8')));
const contexts = new Map();

function isSelf(expr) {
  return expr.nodeType === 'FunctionCall' && expr.kind === 'typeConversion' &&
    expr.typeDescriptions.typeString === 'address' && expr.arguments.length === 1 &&
    expr.arguments[0].nodeType === 'Identifier' && expr.arguments[0].name === 'this' &&
    expr.arguments[0].typeDescriptions.typeIdentifier.startsWith('t_contract');
}

// Record the two operands at a typed interface read. A read does not establish
// a positive allowance or that the selected call uses it.
function reads(spot) {
  const out = [];
  for (const n of walk(spot.func.body)) {
    if (n.nodeType !== 'FunctionCall') continue;
    const member = callable(n);
    if (member.memberName !== 'allowance' || n.arguments.length !== 2) continue;
    const fn = spot.ctx.byId.get(member.referencedDeclaration);
    if (fn?.nodeType !== 'FunctionDefinition' || fn.name !== 'allowance' || fn.parameters.parameters.length !== 2 ||
        fn.returnParameters.parameters.length !== 1 ||
        !fn.parameters.parameters.every(p => p.typeDescriptions.typeString === 'address') ||
        fn.returnParameters.parameters[0]?.typeDescriptions.typeString !== 'uint256' ||
        !['view', 'pure'].includes(fn.stateMutability)) continue;
    const [owner, spender] = n.arguments;
    if (!isSelf(owner) && !isSelf(spender)) continue;
    const ref = spot.ctx.ref(n);
    out.push({file:ref.sha.slice(0, 10), line:ref.line, self_is_owner:isSelf(owner),
      self_is_spender:isSelf(spender), owner:spot.ctx.literal(owner), spender:spot.ctx.literal(spender)});
  }
  return out;
}

// A call in a previous sibling statement has already returned before this
// occurrence is reached. Compare AST spans, not the numeric order of file lines.
function earlierCalls(spot) {
  const start = span(spot.site)[0];
  const earlier = new Set();
  const later = new Set();
  for (const block of walk(spot.func.body)) {
    if (!Array.isArray(block.statements)) continue;
    const index = block.statements.findIndex(stmt => span(stmt)[0] <= start && start < span(stmt)[1]);
    if (index < 0) continue;
    for (const stmt of block.statements.slice(0, index)) {
      for (const n of walk(stmt)) if (n.nodeType === 'FunctionCall') earlier.add(n.id);
    }
  }
  const lines = new Set();
  for (const n of walk(spot.func.body)) {
    if (n.nodeType !== 'FunctionCall') continue;
    const {line} = spot.ctx.ref(n);
    (earlier.has(n.id) ? lines : later).add(line);
  }
  return [...lines].filter(line => !later.has(line)).sort((a,b) => a-b)
    .map(line => ({file:spot.ctx.sha.slice(0, 10), line}));
}

const paths = {};
for (const row of selected.filter(row => requested.has(row.id))) {
  const frames = row.witness.call_path;
  const spots = frames.map((f, i) => {
    const key = row.entry.project + '/' + f.source_sha256;
    if (!contexts.has(key)) {
      const units = scope.units.filter(u => u.project === row.entry.project);
      contexts.set(key, compileContext(units.find(u => u.sha === f.source_sha256), units, pinned));
    }
    const ctx = contexts.get(key);
    if (ctx.error) return null;
    try { return ctx.locate(f, i === frames.length - 1); }
    catch (error) {
      if (!/^source_(function|callsite)_unresolved/.test(error.message)) throw error;
      return null;
    }
  });
  const sameFrame = spots.every(Boolean) && spots.slice(1).every(s => ['internal','private'].includes(s.func.visibility));
  paths[row.id] = {frames:frames.map(f => ({file:f.source_sha256.slice(0, 10), line:f.line})),
    earlier_entry_calls:spots[0] ? earlierCalls(spots[0]) : [],
    directional_reads:sameFrame ? reads(spots[0]) : []};
}
if (Object.keys(paths).length !== requested.size) throw Error('unbound path');
process.stdout.write(JSON.stringify(paths));
