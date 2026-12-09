'use strict';
const {walk,span} = require('../../Scanner/scanner/rules/73-ast.cjs');
const {type,index} = require('../../Scanner/scanner/rules/218-model.cjs');

// Signed occurrences of uint values in an assignment to a scalar storage slot.
// Repeated uses of a stable local refer to the same evaluation. Independent
// calls retain different identities even when their source spelling is equal.
function summarize(ctx) {
  const model=index(ctx.units), out={};
  for (const unit of ctx.units) for (const fn of walk(unit.tree)) {
    if (fn.nodeType!=='FunctionDefinition' || !fn.body) continue;
    const nodes=[...walk(fn.body)];
    if (nodes.some(n=>n.nodeType==='InlineAssembly' || n.nodeType==='UncheckedBlock')) continue;
    const mutated=new Set(), init=new Map();
    for (const n of nodes) {
      const lhs = n.nodeType==='Assignment' ? n.leftHandSide :
        n.nodeType==='UnaryOperation' && ['delete','++','--'].includes(n.operator) ? n.subExpression : null;
      if (lhs) for (const v of walk(lhs)) mutated.add(v.referencedDeclaration);
      if (n.nodeType==='VariableDeclarationStatement' && n.declarations.length===1 && n.initialValue)
        init.set(n.declarations[0].id,n.initialValue);
    }
    const params=new Set(fn.parameters.parameters.map(p=>p.id));
    for (const n of nodes.filter(n=>n.nodeType==='Assignment')) {
      const lhs=n.leftHandSide, slot=model.declarations.get(lhs.referencedDeclaration);
      if (lhs.nodeType!=='Identifier' || !slot?.stateVariable || !/^uint\d+$/.test(type(slot)) ||
          !['+=','-=','='].includes(n.operator)) continue;
      const terms=new Map(), origins=new Map();
      function add(id,sign,route) {
        terms.set(id,(terms.get(id)||0)+sign);
        if (route) {
          if (!origins.has(id)) origins.set(id,[]);
          origins.get(id).push(route);
        }
      }
      function visit(e,sign,route) {
        if (e.nodeType==='TupleExpression' && e.components?.length===1) return visit(e.components[0],sign,route);
        if (e.nodeType==='BinaryOperation' && ['+','-'].includes(e.operator) && !e.function)
          return visit(e.leftExpression,sign,[...route,[e.operator,0]]) &&
                 visit(e.rightExpression,e.operator==='-'?-sign:sign,[...route,[e.operator,1]]);
        if (e.nodeType==='Identifier') {
          const id=e.referencedDeclaration, decl=model.declarations.get(id);
          if (!decl || !/^uint\d+$/.test(type(decl))) return false;
          if (decl.stateVariable) {
            add('state/'+id,sign,route);
            return true;
          }
          if (mutated.has(id) || !(params.has(id)||init.has(id))) return false;
          const alias=init.get(id);
          if (alias?.nodeType==='Literal' || (alias?.nodeType==='Identifier' &&
              !model.declarations.get(alias.referencedDeclaration)?.stateVariable)) return visit(alias,sign,route);
          add('local/'+id,sign,route);
          return true;
        }
        if (e.nodeType==='Literal' && e.kind==='number' && !e.subdenomination && /^[0-9]+$/.test(e.value)) {
          if (BigInt(e.value)!==0n) add('literal/'+e.value,sign,route);
          return true;
        }
        if (e.nodeType==='FunctionCall' && e.kind==='functionCall' && /^uint\d+$/.test(type(e))) {
          add('call/'+span(e).join('/'),sign,route);
          return true;
        }
        return false;
      }
      if (!visit(n.rightHandSide,n.operator==='-='?-1:1,[])) continue;
      if (n.operator==='=') add('state/'+slot.id,-1);
      const [start,end]=span(n);
      (out[unit.path] ||= []).push({start,end,slot:slot.id, terms:Object.fromEntries([...terms].filter(([,v])=>v!==0)),
        origins:Object.fromEntries(origins), formals:fn.parameters.parameters.map(p=>p.id)});
    }
  }
  return out;
}
module.exports={summarize};
