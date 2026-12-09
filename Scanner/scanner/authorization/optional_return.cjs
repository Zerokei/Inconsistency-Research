'use strict';
// A low-level payment decoded by the frontend still needs a successful call and
// the optional ERC20 boolean. Follow the *executed* return chain to both checks.
const {type} = require('../rules/218-model.cjs');
const body = node => node?.nodeType === 'Block' ? node.statements : node ? [node] : [];
const same = (id, v) => v?.nodeType === 'Identifier' && v.referencedDeclaration === id;
const builtin = (c, name) => c?.expression?.typeDescriptions?.typeIdentifier?.startsWith('t_function_'+name+'_');
const hasCode = (expr, param) => expr?.operator==='>' && expr.rightExpression?.value==='0' &&
  expr.leftExpression?.memberName==='length' && expr.leftExpression.expression?.memberName==='code' &&
  same(param,expr.leftExpression.expression.expression);
function aborts(node) {
  const statements = body(node);
  if (statements.length !== 1) return false;
  const s = statements[0];
  if (builtin(s.expression, 'revert')) return true;
  if (s.nodeType === 'IfStatement') return aborts(s.trueBody) && aborts(s.falseBody);
  if (s.nodeType !== 'InlineAssembly' || !s.AST) return false;
  const yul = s.AST.statements;
  return yul.at(-1)?.expression?.functionName?.name === 'revert' &&
    yul.slice(0,-1).every(x => x.nodeType === 'YulVariableDeclaration' && x.value?.functionName?.name === 'mload');
}
function returnsBytes(model, call, success, bytes) {
  const fn = model.declarations.get(call?.expression?.referencedDeclaration);
  if (!fn || fn.modifiers?.length || call.names?.length || !same(success,call.arguments[0]) ||
      !same(bytes,call.arguments[1])) return false;
  const [ok, data] = fn.parameters.parameters;
  const stmts = fn.body?.statements;
  if (stmts?.length !== 1 || stmts[0].nodeType !== 'IfStatement' || !same(ok.id,stmts[0].condition)) return false;
  const good = body(stmts[0].trueBody);
  return good.length===1 && good[0].nodeType==='Return' && same(data.id,good[0].expression) && aborts(stmts[0].falseBody);
}
function validatedBytesDispatch(model, fn, frame) {
  const rows = fn.body?.statements || [];
  if (fn.modifiers?.length || rows.length<3 || rows.at(-1).nodeType!=='Return') return false;
  const assign = rows.at(-2), init = assign.initialValue;
  if (assign.nodeType!=='VariableDeclarationStatement' || assign.declarations.length!==2 ||
      init?.nodeType!=='FunctionCall' || !init.src || !frame.callsite) return false;
  const where = model.evidence(init);
  if (where.start_byte!==frame.callsite.start_byte || where.end_byte!==frame.callsite.end_byte ||
      where.source_sha256!==frame.callsite.source_sha256) return false;
  const head = init.expression.nodeType==='FunctionCallOptions' ? init.expression.expression : init.expression;
  if (head.memberName!=='call' || !head.typeDescriptions?.typeIdentifier?.startsWith('t_function_barecall_')) return false;
  const recv = head.expression.referencedDeclaration;
  const prefix = rows.slice(0,-2);
  if (!prefix.every(s=>builtin(s.expression,'require'))) return false;
  const checked = prefix.some(s=>{
    const test=s.expression.arguments[0];
    if (hasCode(test,recv)) return true;
    const helper=model.declarations.get(test?.expression?.referencedDeclaration);
    const single=helper?.body?.statements;
    return helper && !helper.modifiers.length && test.arguments.length===1 && same(recv,test.arguments[0]) &&
      single?.length===1 && single[0].nodeType==='Return' && hasCode(single[0].expression,helper.parameters.parameters[0].id);
  });
  return checked && assign.declarations.every(Boolean) &&
    returnsBytes(model, rows.at(-1).expression, ...assign.declarations.map(x=>x.id));
}
function checksOptional(fn, child) {
  const rows=fn.body?.statements || [];
  if (fn.modifiers?.length || rows.length!==2 || rows[0].nodeType!=='VariableDeclarationStatement' ||
      rows[0].declarations.length!==1 || rows[0].initialValue?.expression?.referencedDeclaration!==child.id) return false;
  const variable=rows[0].declarations[0]?.id, branch=rows[1], cond=branch.condition;
  if (branch.nodeType!=='IfStatement' || branch.falseBody || cond?.operator!=='>' ||
      cond.rightExpression?.value!=='0' || cond.leftExpression?.memberName!=='length' ||
      !same(variable,cond.leftExpression.expression)) return false;
  const checked=body(branch.trueBody);
  if (checked.length!==1 || !builtin(checked[0].expression,'require')) return false;
  const decode=checked[0].expression.arguments[0];
  return builtin(decode,'abidecode') && type(decode)==='bool' && same(variable,decode.arguments[0]);
}
function checkedOptionalReturn(model, raw, frame) {
  if (frame?.kind!=='low_level') return;
  const parent=f => raw.frames[Number(f.parent?.split(':')[1])-1];
  const declaration=f=>model.declarations.get(f?.declaration?.id);
  let f=parent(frame), fn=declaration(f);
  if (!fn || f.kind!=='library_internal' || !validatedBytesDispatch(model,fn,frame)) return;
  const frames=[frame.id, f.id];
  for (let i=0;i<5;i++) {
    const caller=parent(f), outer=declaration(caller);
    if (!outer || caller.kind!=='library_internal') return;
    frames.push(caller.id);
    if (checksOptional(outer,fn)) {
      // Include the checked dispatch's return helper, whose failure path may bubble data in assembly.
      const verifier=fn => fn?.body?.statements?.at(-1)?.expression?.expression?.referencedDeclaration;
      const dispatch=parent(frame);
      for (const r of raw.frames)
        if (r.parent===dispatch.id && r.declaration?.id===verifier(declaration(dispatch))) frames.push(r.id);
      return frames.map(id=>Number(id.split(':')[1]));
    }
    const body=outer.body?.statements;
    if (outer.modifiers.length || body?.length!==1 || body[0].nodeType!=='Return' ||
        body[0].expression?.expression?.referencedDeclaration!==fn.id) return;
    f=caller; fn=outer;
  }
}
module.exports={checkedOptionalReturn};
