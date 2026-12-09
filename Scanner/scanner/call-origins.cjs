'use strict';

// Trace the receiver of one compiler-identified call. Local aliases are usable only
// when their possible definitions agree. Never join a target by its Solidity name.
const {walk, nodes, callable, span} = require('./rules/73-ast.cjs');
const {selector} = require('./runtime-scope.cjs');

const unknown = {kind:'unknown'};
const addressType = n => /^(?:address(?: payable)?|contract [\w.$]+)$/.test(n?.typeDescriptions?.typeString || '');
function same(values) {
  if (!values.length) return unknown;
  const bases=values.map(({path_dependent,...base})=>JSON.stringify(base));
  if (!bases.every(v=>v===bases[0])) return unknown;
  return values.some(v=>v.path_dependent) ? {...values[0],path_dependent:true} : values[0];
}

const controlScopes=new WeakMap();
function scopes(method, node) {
  if (!controlScopes.has(method)) {
    const scopesByNode=new WeakMap();
    function visit(n,stack) {
      if (!n) return;
      if (['IfStatement','ForStatement','WhileStatement','DoWhileStatement','TryStatement','Conditional'].includes(n.nodeType))
        stack=[...stack,n];
      scopesByNode.set(n,stack);
      for (const child of nodes(n)) visit(child,stack);
    }
    visit(method.body,[]);
    controlScopes.set(method,scopesByNode);
  }
  return controlScopes.get(method).get(node) || [];
}

function precedes(method, write, read) {
  if (!read.src || span(write)[0]<span(read)[0]) return true;
  const readScopes=scopes(method,read);
  return scopes(method,write).some(s=>['ForStatement','WhileStatement','DoWhileStatement'].includes(s.nodeType) && readScopes.includes(s));
}

function fixedInitializer(index, field) {
  index.initializers ||= new Map();
  if (index.initializers.has(field.node)) return index.initializers.get(field.node);
  const values=[];
  if (field.node.value) values.push({expr:field.node.value,method:field});
  for (const owner of index.owners) {
    const ctor=owner.node.nodes.find(n=>n.kind==='constructor' || n.isConstructor);
    if (!ctor?.body) continue;
    for (const n of walk(ctor.body)) {
      if (n.nodeType!=='Assignment' || index.ref(owner.view,n.leftHandSide.referencedDeclaration)?.node!==field.node) continue;
      const unconditional=ctor.body.statements.some(s=>s.expression===n);
      const expr=unconditional && owner.node===field.owner.node && n.operator==='=' ? n.rightHandSide : null;
      values.push({expr,method:{view:owner.view,owner,node:ctor}});
    }
  }
  const result=values.length===1 && [...walk(values[0].expr)].some(n=>n.nodeType==='NewExpression') ? values[0] : null;
  index.initializers.set(field.node,result);
  return result;
}

function signature(fn) {
  const args = fn.parameters?.parameters || [];
  return fn.name+'('+args.map(p=>addressType(p) ? 'address' : p.typeDescriptions.typeString.replace(/ (memory|calldata|storage)( ref| pointer)?/g,'')).join(',')+')';
}

function ordered(call, parameters, receiver) {
  if (!call.arguments) return [];
  if (call.names?.length) return parameters.map(p=>call.arguments[call.names.indexOf(p.name)]);
  return receiver && parameters.length===call.arguments.length+1 ? [receiver,...call.arguments] : call.arguments;
}

function frame(method, chain) {
  return {...method,chain,bindings:new Map()};
}

function enter(caller, call, callee) {
  const head=call.nodeType==='ModifierInvocation' ? call.modifierName : callable(call), params=callee.node.parameters.parameters;
  const actual=ordered(call,params,head.expression);
  return {...callee,chain:caller.chain,bindings:new Map(params.map((p,i)=>[p.id,{frame:caller,expr:actual[i]}])),caller,call};
}

function returnExpressions(fn) {
  const explicit=[...walk(fn.body)].filter(n=>n.nodeType==='Return' && n.expression).map(n=>n.expression);
  const outputs=fn.returnParameters.parameters;
  if (outputs.length!==1) return [];
  const output=outputs[0];
  if (output.name) {
    const assigned=[...walk(fn.body)].some(n=>n.nodeType==='Assignment' && n.leftHandSide.referencedDeclaration===output.id);
    if (assigned) explicit.push({nodeType:'Identifier',referencedDeclaration:output.id});
  }
  return explicit;
}

function argumentKey(ctx, arg) {
  if (arg?.nodeType!=='Identifier') return null;
  const bound=ctx.bindings.get(arg.referencedDeclaration);
  return bound ? argumentKey(bound.frame,bound.expr) : JSON.stringify([ctx.view.path,arg.referencedDeclaration]);
}

function priorFieldWrite(index, ctx, read, field) {
  function search(method, before, seen, chain) {
    if (seen.has(method.node)) return null;
    seen.add(method.node);
    for (const root of [...(method.node.modifiers || []), method.node.body]) for (const n of walk(root)) {
      if (before && root===method.node.body && !precedes(method.node,n,before)) continue;
      const lhs=n.nodeType==='Assignment' ? n.leftHandSide : n.nodeType==='UnaryOperation' && n.operator==='delete' ? n.subExpression : null;
      if (lhs && index.ref(method.view,lhs.referencedDeclaration)?.node===field.node)
        return {kind:'written_before_read',source:method.view.path,line:method.view.location(n).startLine,member:field.node.name};
      if (n.nodeType==='ModifierInvocation' || n.nodeType==='FunctionCall') {
        const callee=internal(index,method,n,chain);
        if (callee) {
          const found=search(callee,null,seen,chain);
          if (found) return found;
        }
      }
    }
    return null;
  }
  for (let f=ctx,at=read;f;at=f.call,f=f.caller) {
    const write=search(f,at,new Set(),f.chain || index.lineage(f.owner));
    if (write) return write;
  }
  return null;
}

function origin(index, ctx, expr, memberPath=[], depth=0) {
  if (!expr || depth>32) return unknown;
  const next = (e, path=memberPath, f=ctx) => origin(index,f,e,path,depth+1);
  if (expr.nodeType==='Literal') {
    const value=expr.kind==='hexString' ? '0x'+expr.hexValue : expr.value;
    return memberPath.length || value==null || expr.subdenomination ? unknown : {kind:'literal',value};
  }
  if (expr.nodeType==='Conditional') return same([next(expr.trueExpression),next(expr.falseExpression)]);
  if (expr.nodeType==='MemberAccess') {
    if (expr.expression.typeDescriptions?.typeIdentifier==='t_magic_message' && expr.memberName==='sender') return {kind:'sender'};
    return next(expr.expression,[expr.memberName,...memberPath]);
  }
  if (expr.nodeType==='FunctionCall') {
    const head=callable(expr), callee=index.ref(ctx.view,head.referencedDeclaration);
    if (expr.kind==='typeConversion' && expr.arguments.length===1) {
      const arg=expr.arguments[0];
      if (addressType(expr) && addressType(arg)) return next(arg);
      if (addressType(expr) && arg.nodeType==='Literal' && /^(0x[0-9a-f]+|[0-9]+)$/i.test(arg.value)) {
        const value=BigInt(arg.value);
        if (value<2n**160n && !memberPath.length) return {kind:'literal',value:'0x'+value.toString(16).padStart(40,'0')};
      }
      return unknown;
    }
    if (head.nodeType==='NewExpression' && !memberPath.length) {
      const type=head.typeName;
      const host=index.ref(ctx.view,type.referencedDeclaration ?? type.pathNode?.referencedDeclaration);
      if (host?.node.nodeType==='ContractDefinition') return {kind:'creation',source:host.view.path,
        contract:host.node.name,sha256:host.view.sha,at:{source:ctx.view.path,line:ctx.view.location(expr).startLine,byte:span(expr)[0]}};
    }
    if (expr.kind==='structConstructorCall' && memberPath.length && callee?.node.nodeType==='StructDefinition') {
      const fields=callee.node.members;
      return next(ordered(expr,fields)[fields.findIndex(f=>f.name===memberPath[0])],memberPath.slice(1));
    }
    if (head.nodeType==='Identifier' && callee?.node.nodeType==='FunctionDefinition') {
      const impl=internal(index,ctx,expr,ctx.chain || index.lineage(ctx.owner));
      if (!impl) return unknown;
      const inner=enter(ctx,expr,impl);
      return same(returnExpressions(impl.node).map(value=>next(value,memberPath,inner)));
    }
    if (head.nodeType==='MemberAccess' && !memberPath.length && addressType(expr) && callee &&
        (['view','pure'].includes(callee.node.stateMutability) || callee.node.stateVariable)) {
      const target=next(head.expression,[]);
      if (target.kind!=='field') return unknown;
      let sig, args=expr.arguments;
      if (callee.node.stateVariable) {
        const types=[];
        for(let t=callee.node.typeName;t?.nodeType==='Mapping';t=t.valueType) types.push(t.keyType.typeDescriptions.typeString);
        sig=callee.node.name+'('+types.join(',')+')';
      } else {
        sig=signature(callee.node);
        args=ordered(expr,callee.node.parameters.parameters);
      }
      const keys=args.map(a=>argumentKey(ctx,a));
      return {kind:'getter',field:target,member:sig,selector:selector(callee.node),arguments:args.map((a,i)=>{
        const value=next(a,[]);
        if (value.kind==='literal') return {value:value.value};
        const expression=a ? ctx.view.raw.subarray(...span(a)).toString() : '?';
        const first=keys[i]==null ? i : keys.indexOf(keys[i]);
        return first===i ? {expression} : {expression,same_as:first};
      }),source:ctx.view.path,line:ctx.view.location(expr).startLine,byte:span(expr)[0]};
    }
    return unknown;
  }
  if (expr.nodeType!=='Identifier') return unknown;
  if (expr.name==='this' && !ctx.view.references.has(expr.referencedDeclaration) && !memberPath.length) return {kind:'self'};
  const id=expr.referencedDeclaration, decl=index.ref(ctx.view,id);
  if (decl?.node.stateVariable && addressType(decl.node) && !memberPath.length) {
    // Require one unconditional creation. Newer compilers allow multiple
    // constructor assignments to an immutable, including in derived constructors.
    if (decl.node.mutability==='immutable') {
      const initializer=fixedInitializer(index,decl);
      if (initializer) {
        const created=next(initializer.expr,[],frame(initializer.method));
        if (created.kind==='creation') return created;
      }
    }
    if (decl.node.mutability!=='immutable') {
      const write=priorFieldWrite(index,ctx,expr,decl);
      if (write) return write;
    }
    return {kind:'field',storage:decl.node.mutability==='immutable' ? 'immutable' : 'storage',
      member:decl.node.name,source:decl.view.path,contract:decl.owner.node.name};
  }
  const definitions=[];
  // Both whole-struct assignments and writes to a selected member can affect a read.
  for (const n of walk(ctx.node.body)) {
    if (n.nodeType==='VariableDeclarationStatement' && n.initialValue) {
      const at=n.declarations.findIndex(d=>d?.id===id);
      if (at>=0) definitions.push(n.declarations.length===1 ? next(n.initialValue) : unknown);
    } else if (n.nodeType==='Assignment' || (n.nodeType==='UnaryOperation' && ['delete','++','--'].includes(n.operator))) {
      let left=n.leftHandSide || n.subExpression;
      const fields=[];
      while(left?.nodeType==='MemberAccess') { fields.unshift(left.memberName); left=left.expression; }
      if (left?.referencedDeclaration===id && fields.every((name,i)=>memberPath[i]===name)) {
        if (!precedes(ctx.node,n,expr)) continue;
        const value=n.operator==='=' ? next(n.rightHandSide,memberPath.slice(fields.length)) : unknown;
        definitions.push(scopes(ctx.node,n).length ? {...value,path_dependent:true} : value);
      }
    }
  }
  const param=ctx.node.parameters?.parameters.find(p=>p.id===id);
  if (param) {
    const binding=ctx.bindings.get(id);
    definitions.push(binding ? next(binding.expr,memberPath,binding.frame) : {kind:'parameter',id,fields:memberPath});
  }
  return same(definitions);
}

function internal(index, ctx, n, chain) {
  const head=n.nodeType==='ModifierInvocation' ? n.modifierName : callable(n);
  const qualified=head.nodeType==='MemberAccess' && index.ref(ctx.view,head.expression.referencedDeclaration);
  const explicitBase=qualified?.node?.nodeType==='ContractDefinition' && chain.some(h=>h.node===qualified.node);
  if (n.nodeType!=='ModifierInvocation' && (n.kind!=='functionCall' ||
      !(head.nodeType==='Identifier' || explicitBase || (head.nodeType==='MemberAccess' && ['this','super'].includes(head.expression.name))))) return null;
  const target=index.ref(ctx.view,head.referencedDeclaration);
  if (!target?.owner || !['FunctionDefinition','ModifierDefinition'].includes(target.node.nodeType) ||
      !chain.some(o=>o.node===target.owner.node)) return null;
  if (explicitBase || target.node.visibility==='private') return target.node.body ? target : null;
  const after=head.expression?.name==='super' ? chain.findIndex(o=>o.node===ctx.owner.node)+1 : 0;
  for (const owner of chain.slice(after)) {
    const node=owner.node.nodes.find(node=>node.body && (node===target.node ||
      [...(node.baseFunctions||[]),...(node.baseModifiers||[]),node.superFunction].some(id=>index.ref(owner.view,id)?.node===target.node) ||
      ((target.node.virtual || after>0) && node.nodeType==='FunctionDefinition' && selector(node)===selector(target.node))));
    if (node) return {node,view:owner.view,owner};
  }
  return null;
}

module.exports={frame, origin, enter, internal, signature, addressType};
