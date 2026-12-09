'use strict';
// Summarize the suffix carried by a linear calldata copy. Offsets form a*n+b.
const {walk}=require('../rules/73-ast.cjs');
const {signature}=require('../rules/218-model.cjs');
const {keccak256}=require('js-sha3');
const builtin=(x,name)=>x?.nodeType==='YulFunctionCall' && x.functionName.name===name;
const literal=x=>x?.nodeType==='YulLiteral' && /^(0x[0-9a-f]+|\d+)$/i.test(x.value) ? BigInt(x.value) : null;
const zero=([n,b])=>n===0 && b===0;
function affine(expr,vars) {
  const val=literal(expr);
  if (val!==null && val<0x10000000n) return [0,Number(val)];
  if (builtin(expr,'calldatasize')) return [1,0];
  if (expr?.nodeType==='YulIdentifier') return vars.get(expr.name);
  if (!builtin(expr,'add') && !builtin(expr,'sub')) return;
  const [a,b]=expr.arguments.map(arg=>affine(arg,vars));
  if (a && b) {
    const sign=builtin(expr,'add') ? 1 : -1;
    return [a[0]+sign*b[0],a[1]+sign*b[1]];
  }
}
function decodedAddress(expr,vars=new Map()) {
  const shifted=builtin(expr,'shr') && literal(expr.arguments[0])===96n ? expr.arguments[1] :
    builtin(expr,'div') && literal(expr.arguments[1])===(1n<<96n) ? expr.arguments[0] : null;
  if (!builtin(shifted,'calldataload')) return;
  const at=affine(shifted.arguments[0],vars);
  if (at?.[0]===1 && at[1]<=-20) return -at[1];
}
function summary(block) {
  const vars=new Map();
  let copy, word, suffix;
  for (const stmt of block.AST?.statements || []) {
    const x=stmt.expression || stmt.value;
    if (!x) return;
    const op=x.functionName?.name, args=x.arguments || [];
    if (op==='call' || op==='delegatecall') {
      const i=op==='call' ? 3 : 2;
      const start=affine(args[i],vars),size=affine(args[i+1],vars);
      if (!start || !zero(start) || size?.[0]!==1 || !copy || !suffix) return;
      const [dest,src,len]=copy;
      if (src[0] || dest[0] || len[0]!==1 || src[1]+len[1]!==0 ||
          suffix[0]!==1 || suffix[1]!==dest[1]+len[1] || size[1]!==suffix[1]+20) return;
      return {op,appended:size[1]-suffix[1],prefix:dest[1],skip:src[1],selector:word?.toString(16).padStart(64,'0').slice(0,8)};
    }
    if (stmt.nodeType==='YulVariableDeclaration' && stmt.variables.length===1) {
      const v=affine(x,vars);
      if (!v) return;
      vars.set(stmt.variables[0].name,v);
    } else if (op==='calldatacopy' && !copy && !suffix) {
      copy=args.map(a=>affine(a,vars));
      if (!copy.every(Boolean)) return;
    } else if (op==='mstore') {
      const offset=affine(args[0],vars),value=args[1];
      if (!offset) return;
      if (!copy && zero(offset) && literal(value)!==null) word=literal(value);
      else if (copy && !suffix && builtin(value,'shl') && literal(value.arguments[0])===96n &&
               builtin(value.arguments[1],'caller')) suffix=offset;
      else return;
    } else return;
  }
}
function forwarding(model) {
  const summaries=[];
  for (const owner of model.contracts) for (const fn of owner.nodes) {
    if (fn.nodeType!=='FunctionDefinition' || !['external','public'].includes(fn.visibility) || !fn.body) continue;
    for (const block of walk(fn.body)) if (block.nodeType==='InlineAssembly') {
      const result=summary(block);
      if (!result) continue;
      const unit=model.source(fn);
      summaries.push({...result,signature:signature(fn),kind:fn.kind,site:[unit.path,unit.lineAt(block)]});
    }
  }
  const routes=[];
  for (const outer of summaries.filter(s=>s.kind==='fallback' && s.op==='call' && s.prefix===4 && !s.skip))
    for (const inner of summaries.filter(s=>s.op==='delegatecall' && !s.prefix && s.skip===outer.prefix))
      if (keccak256(inner.signature).slice(0,8)===outer.selector)
        routes.push({offset:outer.appended+inner.appended,wrapper:outer.site,dispatcher:inner.site,selector:outer.selector,
          condition:'wrapper calls this dispatcher and its configured delegate is the current host'});
  return routes;
}
module.exports={decodedAddress,forwarding};
