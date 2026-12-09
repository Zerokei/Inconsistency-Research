'use strict';

// Additional offline evidence for same-entry grant instructions. Only identify
// grants whose spender and the terminal CALL receiver are the same bound input.
const fs = require('node:fs');
const {walk, callable} = require('../73-smt-path-feasibility/ast.cjs');
const {runPlan} = require('../71-forwarding-census/v5/smt/v2/run.cjs');
const {compileContext, loadContexts} = require('../71-forwarding-census/v5/smt/v2/compile-context.cjs');
const v2 = require('../71-forwarding-census/v5/smt/v2/manifest.json');

function isApprove(fn) {
  const params = fn?.parameters?.parameters || [];
  return fn?.name === 'approve' && fn.functionSelector === '095ea7b3' && params.length === 2 &&
    params[0].typeDescriptions.typeString === 'address' && params[1].typeDescriptions.typeString === 'uint256';
}

function approveInstruction(ctx, expression) {
  const fn = ctx.byId.get(expression.referencedDeclaration);
  if (isApprove(fn)) return true;
  const owner = ctx.byId.get(fn?.scope);
  if (owner?.contractKind !== 'library' || fn.visibility !== 'internal' || fn.modifiers?.length) return false;
  const params = fn.parameters.parameters;
  const statements = fn.body?.statements;
  if (params.length !== 3 || !statements?.length) return false;
  const tail = statements.at(-1).expression;
  if (tail?.nodeType !== 'FunctionCall' || tail.arguments.length !== 2 ||
      tail.arguments[0].referencedDeclaration !== params[0].id) return false;
  const helper = ctx.byId.get(callable(tail).referencedDeclaration);
  if (!helper || helper.scope !== fn.scope || !['internal','private'].includes(helper.visibility)) return false;
  const encode = tail.arguments[1];
  if (encode?.nodeType !== 'FunctionCall' || !encode.expression.typeDescriptions?.typeIdentifier.startsWith('t_function_abiencodewithselector_')) return false;
  const [selector, spender, quantity] = encode.arguments;
  return encode.arguments.length === 3 && selector?.memberName === 'selector' &&
    isApprove(ctx.byId.get(selector.expression?.referencedDeclaration)) &&
    selector.expression.expression?.referencedDeclaration === params[0].id &&
    spender?.referencedDeclaration === params[1].id && quantity?.referencedDeclaration === params[2].id;
}

function sourceParameter(expr, bindings) {
  if (expr?.nodeType === 'Identifier') return bindings.get(expr.referencedDeclaration);
  if (expr?.kind === 'typeConversion' && expr.arguments.length === 1 &&
      [expr, expr.arguments[0]].every(n => /^(t_address|t_contract)/.test(n.typeDescriptions?.typeIdentifier))) {
    return sourceParameter(expr.arguments[0], bindings);
  }
}

function terminalParameter(spots) {
  let bindings = new Map(spots[0].func.parameters.parameters.map(p => [p.id, p.id]));
  for (let i = 0; i + 1 < spots.length; i++) {
    const call = spots[i].site, member = callable(call), fn = spots[i+1].func;
    if (member.referencedDeclaration !== fn.id || !['private','internal'].includes(fn.visibility)) return;
    const pars = fn.parameters.parameters;
    const values = pars.length === call.arguments.length + 1 && member.nodeType === 'MemberAccess' ?
      [member.expression, ...call.arguments] : call.arguments;
    if (values.length !== pars.length) return;
    bindings = new Map(pars.map((p,j)=>[p.id,sourceParameter(values[j],bindings)]));
  }
  return sourceParameter(callable(spots.at(-1).site).expression, bindings);
}

function extract(spots, available) {
  const {ctx,func} = spots[0];
  const parameter = terminalParameter(spots);
  if (parameter === undefined) return [];
  // A changed or aliased local parameter would invalidate the simple identity proof.
  for (const {func:f} of spots) {
    if ([...walk(f.body)].some(n => n.nodeType === 'InlineAssembly' ||
        (n.nodeType === 'Assignment' && [...walk(n.leftHandSide)].some(x =>
          f.parameters.parameters.some(p => p.id === x.referencedDeclaration))) ||
        (n.nodeType === 'UnaryOperation' && ['++','--','delete'].includes(n.operator) &&
          f.parameters.parameters.some(p => p.id === n.subExpression?.referencedDeclaration)))) return [];
  }
  const out = [];
  const statements = [...walk(func.body)].filter(n => n.nodeType.endsWith('Statement'));
  for (const stmt of statements) {
    const n = stmt.expression;
    if (stmt.nodeType !== 'ExpressionStatement' || n?.nodeType !== 'FunctionCall' || n.arguments.length !== 2 ||
        n.arguments[0].referencedDeclaration !== parameter || !approveInstruction(ctx, callable(n))) continue;
    const {line} = ctx.ref(n);
    if (statements.some(s => s !== stmt && ctx.ref(s).line === line)) continue;
    if (available.includes(line)) out.push({file:ctx.sha.slice(0,10),line});
  }
  return out;
}

const wanted=JSON.parse(fs.readFileSync(0,'utf8'));
const {scope,selected}=runPlan(), pinned=loadContexts(v2), cache=new Map();
const result={};
for (const row of selected.filter(r=>Object.hasOwn(wanted,r.id))) {
  result[row.id]=[];
  const frames=row.witness.call_path;
  const src=frames[0].source_sha256;
  if (!frames.every(f=>f.source_sha256===src) || !wanted[row.id].length) continue;
  const project=row.entry.project, key=project+'/'+src;
  if (!cache.has(key)) {
    const units=scope.units.filter(u=>u.project===project);
    cache.set(key,compileContext(units.find(u=>u.sha===src),units,pinned));
  }
  const ctx=cache.get(key);
  if (ctx.error) continue;
  let spots;
  try { spots=frames.map((f,i)=>ctx.locate(f,i===frames.length-1)); }
  catch (e) { if (/^source_(function|callsite)_unresolved/.test(e.message)) continue; throw e; }
  result[row.id]=extract(spots,wanted[row.id]);
}
process.stdout.write(JSON.stringify(result));
