'use strict';

const {walk, nodes, callable} = require('./73-ast.cjs');
const {publicFunctions} = require('../runtime-scope.cjs');
const params = n => n.parameters?.parameters || [];
const name = n => n?.name || n?.namePath || n?.pathNode?.name || '';
const words = s => (s || '').replace(/([a-z0-9])([A-Z])/g, '$1 $2').toLowerCase().match(/[a-z]+/g) || [];
const norm = s => (s || '').replace(/^_+|_+$/g,'').toLowerCase();
const locKey = loc => loc.path+':'+loc.start;
const text = (v,n) => {const loc=v.location(n); return v.text.slice(loc.start,loc.end);};
const fields = ['read','write','cells','joint','helpers','external','actors','flows','names','guards','events','directions'];
const empty = () => Object.fromEntries(fields.map(k=>[k,new Set()]));
function merge(...groups) {
  const out=empty();
  for (const g of groups) for (const k of fields) for (const value of g[k]) out[k].add(value);
  return out;
}

function indexSources(views) {
  const byLocation=new Map(), contracts=[], free=[];
  for (const view of views) {
    function record(node,owner) {
      const loc=view.location(node);
      const rec={node,view,owner,loc,key:locKey(loc)};
      byLocation.set(rec.key,rec);
      return rec;
    }
    function method(n,c) {
      const m=record(n,c);
      m.sig=name(n)+'('+params(n).map(p=>text(view,p.typeName).replace(/\s/g,'')).join(',')+')';
      return m;
    }
    for (const n of view.tree.nodes) {
      if (n.nodeType==='FunctionDefinition') {free.push(method(n,null)); continue;}
      if (n.nodeType!=='ContractDefinition') continue;
      const c=record(n,null); c.methods=[]; c.fields=new Map(); contracts.push(c);
      for (const member of n.nodes) {
        if (['FunctionDefinition','ModifierDefinition'].includes(member.nodeType)) c.methods.push(method(member,c));
        if (member.nodeType==='VariableDeclaration') c.fields.set(member.name,record(member,c));
      }
    }
  }
  function ref(view,id) {
    const loc=view.references.get(id);
    return loc && byLocation.get(locKey(loc));
  }
  function lineage(c,seen=new Set()) {
    if (!c || seen.has(c)) return [];
    const exact=c.node.linearizedBaseContracts?.map(id=>ref(c.view,id));
    if (exact?.length && exact.every(Boolean)) return exact;
    if (c.view.runtimeScope && c.view.mode==='typed') return [c];
    seen.add(c);
    const parents=c.node.baseContracts.map(b=>name(b.baseName).split('.').at(-1)).reverse();
    return [c,...parents.flatMap(p=>{
      const options=contracts.filter(t=>t.node.name===p);
      return lineage(options.find(t=>t.view===c.view)||(options.length===1&&options[0]),seen);
    })];
  }
  const parents=new Set(contracts.flatMap(c=>lineage(c).slice(1)));
  const roots=contracts.filter(c=>c.node.contractKind==='contract' && !c.node.abstract &&
    (c.view.runtimeScope && c.view.mode==='typed' ? c.node.fullyImplemented!==false : !parents.has(c)) &&
    c.view.production(c.node) && !/^(?:Mock|Test|Harness)(?:[A-Z_]|$)/.test(c.node.name));
  return {roots,lineage,ref,free,contracts};
}

function callerContext(runtime,index) {
  const chain=index.lineage(runtime);
  const methods=chain.flatMap(c=>c.methods);
  const entries=new Map();
  const exposed=runtime.view.runtimeScope && chain.every(c=>c.view.mode==='typed')
    ? new Set(publicFunctions(chain).map(m=>m.node)) : null;
  for (const m of methods) {
    if (!['public','external'].includes(m.node.visibility) || !m.node.body || !m.node.name || m.node.isConstructor ||
        m.node.name===m.owner.node.name || m.node.nodeType!=='FunctionDefinition' ||
        ['constructor','receive','fallback'].includes(m.node.kind) || !(exposed ? exposed.has(m.node) : m.view.production(m.node))) continue;
    if (!entries.has(m.sig)) entries.set(m.sig,m);
  }
  function target(m,head,argc,modifier=false) {
    const resolved=index.ref(m.view,head.referencedDeclaration);
    const direct=resolved?.sig?resolved:undefined;
    const member=head.nodeType==='MemberAccess';
    const base=head.expression?.name;
    if (member && base!=='super' && base!=='this') {
      if (direct?.owner?.node.contractKind==='library' || (direct?.owner && chain.includes(direct.owner) && base===direct.owner.node.name)) return direct;
      return undefined;
    }
    if (direct && (!direct.owner || direct.node.visibility==='private')) return direct;
    const search=base==='super'?chain.slice(chain.indexOf(m.owner)+1).flatMap(c=>c.methods):methods;
    const choices=search.filter(t=>t.node.name===(name(head)||head.memberName) &&
      params(t.node).length===argc && !!t.node.body && (t.node.nodeType==='ModifierDefinition')===modifier);
    if (direct) return (base==='super' || direct.node.virtual || direct.node.overrides || !direct.node.body)
      ? choices.find(x=>x.sig===direct.sig) || direct : direct;
    if (choices.length && new Set(choices.map(x=>x.sig)).size===1) return choices[0];
    if (!member && !modifier && !choices.length) {
      const free=index.free.filter(x=>x.view===m.view && x.node.name===name(head) && params(x.node).length===argc);
      if (free.length===1) return free[0];
    }
  }
  return {runtime,index,chain,entries,target,storageId:runtime.key};
}

function summarize(ctx,m,bindings) {
  const buckets=new Map(), choices=new Map(), edges=[];
  const byName=new Map(params(m.node).map(p=>[p.name,bindings.get(p.name)||norm(p.name)]));
  const aliases=new Map(),types=new Map(), locals=new Set();
  for (const p of params(m.node)) {types.set(p.name,text(m.view,p.typeName));locals.add(p.name);}
  const root=ctx.storageId;
  const sender=bindings.get('@sender')||'msg.sender';
  const position=n=>n ? Number(n.src.split(':')[0]) : -1;
  const bucket=(trail,node)=>{
    const at=position(node), key=trail.join('|')+'@'+at;
    if (!buckets.has(key)) buckets.set(key,{trail,at,f:empty()});
    return buckets.get(key).f;
  };
  function field(n) {
    if (!n || n.nodeType!=='Identifier') return;
    const resolved=ctx.index.ref(m.view,n.referencedDeclaration);
    if (resolved?.node.stateVariable) return resolved;
    if (locals.has(n.name) || m.view.mode==='typed') return;
    return ctx.index.lineage(m.owner).map(c=>c.fields.get(n.name)).find(Boolean);
  }
  const origin=(n,depth=0)=>{
    if (!n || depth>8) return '?';
    if (n.nodeType==='Identifier') return byName.get(n.name)||norm(n.name);
    if (n.nodeType==='Literal') return String(n.value??'?');
    if (n.nodeType==='MemberAccess') {
      if(n.expression?.name==='msg' && n.memberName==='sender') return sender;
      return origin(n.expression,depth+1)+'.'+norm(n.memberName);
    }
    if (n.nodeType==='IndexAccess') return origin(n.baseExpression,depth+1)+'['+origin(n.indexExpression,depth+1)+']';
    if (n.nodeType==='FunctionCall') {
      const h=callable(n);
      const label=name(h)||h.memberName||h.typeName?.name||'cast';
      return norm(label)+'('+n.arguments.map(a=>origin(a,depth+1)).join(',')+')';
    }
    return '?';
  };
  function slot(n) {
    if (!n) return;
    if (n.nodeType==='Identifier') {
      if (aliases.has(n.name)) return aliases.get(n.name);
      const decl=field(n);
      if (decl && !decl.node.constant) return {base:root+'/'+decl.key,tail:'',keys:[],prefixes:[]};
      return;
    }
    if (n.nodeType!=='IndexAccess' && n.nodeType!=='MemberAccess') return;
    const indexed=n.nodeType==='IndexAccess', parent=slot(indexed?n.baseExpression:n.expression);
    if (!parent) return;
    if (!indexed) return {...parent,tail:parent.tail+'.'+n.memberName};
    const key=origin(n.indexExpression);
    const tail=parent.tail+'['+key+']';
    return {...parent,tail,keys:[...parent.keys,key],prefixes:[...parent.prefixes,tail]};
  }
  function addAccess(n,mode,f) {
    const s=slot(n);
    if (!s) return false;
    if (mode!=='write') f.read.add(s.base);
    if (mode!=='read') f.write.add(s.base);
    for(const tail of new Set([...s.prefixes,s.tail])) if (tail && !tail.includes('?')) {
      f.cells.add(s.base+tail);
      if (tail.includes('[msg.sender]')) f.joint.add(s.base+tail);
    }
    return true;
  }
  function targetTag(receiver) {
    const s=slot(receiver);
    if (s) return s.base+s.tail;
    if (receiver?.nodeType==='FunctionCall' && receiver.arguments.length===1) return targetTag(receiver.arguments[0])+' as '+(name(callable(receiver))||'cast');
    const arg=origin(receiver);
    return (types.get(receiver?.name)||'expr')+'@'+(arg==='?'?m.key+'#'+receiver?.src:arg);
  }
  function recordCall(head,args,trail,modifier=false,options=null) {
    const f=bucket(trail,head);
    let callee=ctx.target(m,head,args.length,modifier), nextContext=ctx;
    const member=head.memberName;
    const selfCall=member && head.expression?.name==='this';
    if(member && !callee && !selfCall) {
      const fieldRef=field(head.expression);
      const receiver=fieldRef?.node.mutability==='immutable'?fieldRef.node.value:head.expression;
      const creation=receiver?.nodeType==='FunctionCall' && callable(receiver);
      if(creation?.nodeType==='NewExpression') {
        const concrete=ctx.index.ref(m.view,creation.typeName.referencedDeclaration);
        const declaration=ctx.index.ref(m.view,head.referencedDeclaration);
        if(concrete?.methods && declaration?.sig) {
          nextContext=callerContext(concrete,ctx.index);
          nextContext.storageId=root+'/'+(fieldRef?.key || m.key+'@new'+position(creation));
          callee=nextContext.entries.get(declaration.sig);
        }
      }
    }
    const library=callee?.owner?.node.contractKind==='library';
    const usingFor=library && member && params(callee.node).length===args.length+1;
    const actual=usingFor?[head.expression,...args]:args;
    if (callee?.node.body) {
      f.helpers.add(callee.key);
      const values=params(callee.node).map((p,i)=>[p.name,origin(actual[i])]);
      values.push(['@sender',selfCall||nextContext!==ctx?'self@'+root:sender]);
      edges.push({callee,context:nextContext,trail,at:position(head),args:values});
    }
    if (!member || ['push','pop'].includes(member)) return;
    if (callee?.node.body && callee.owner?.node.contractKind!=='library' && !selfCall && nextContext===ctx) return;
    const known=ctx.index.ref(m.view,head.referencedDeclaration);
    const tokenLibrary=library && /^(safeTransfer|safeTransferFrom)$/.test(member);
    const assetExpr=tokenLibrary?actual[0]:head.expression;
    if(!assetExpr) return;
    const receiver=targetTag(assetExpr);
    const op=known?.sig || (member+'/'+args.length);
    if (!callee?.node.body || selfCall || nextContext!==ctx) f.external.add(receiver+'::'+op);
    const type=assetExpr.typeDescriptions?.typeString||types.get(assetExpr.name)||'';
    const isNative=!tokenLibrary && /^address(?: payable)?$/.test(type);
    const tokenType=/ERC20|ERC721|ERC1155/i.test(type+' '+text(m.view,assetExpr)) ||
      (tokenLibrary && /Safe(?:ERC20|TransferLib)/i.test(callee.owner.node.name));
    const arg=(tokenLibrary?actual.slice(1):args).map(x=>origin(x));
    let from,to,asset;
    if (options?.names?.includes('value') || (isNative && ['send','transfer'].includes(member))) {
      from='self';to=origin(head.expression);asset='native';
    } else if (tokenType && ['transferFrom','safeTransferFrom'].includes(member) && arg.length>=3) {
      [from,to]=arg;asset=receiver;
    } else if (tokenType && ['transfer','safeTransfer'].includes(member) && arg.length===2) {
      from='self';to=arg[0];asset=receiver;
    }
    if (asset && from!=='?' && to!=='?') {
      f.flows.add(asset+'|'+from+'>'+to);
      f.actors.add('payer='+from);f.actors.add('recipient='+to);
    }
  }
  function visit(n,trail=[],mode='read') {
    if (!n) return;
    const f=bucket(trail,n);
    if (n.nodeType==='IfStatement' || n.nodeType==='Conditional') {
      visit(n.condition,trail);
      // Source identity includes the method and predicate location across call contexts.
      const tag=root+'/'+m.key+'@'+position(n);
      choices.set(tag,{parent:trail,at:position(n.condition)+Number(n.condition.src.split(':')[1]),
        end:position(n)+Number(n.src.split(':')[1])});
      const before=new Map(byName), stored=new Map(aliases), originalLocals=new Set(locals), originalTypes=new Map(types);
      const reset=()=>{
        for (const [map,saved] of [[byName,before],[aliases,stored],[types,originalTypes]]) {
          map.clear();for(const [k,v] of saved)map.set(k,v);
        }
        locals.clear();for(const k of originalLocals)locals.add(k);
      };
      visit(n.trueBody||n.trueExpression,[...trail,tag+'=T']);
      reset();visit(n.falseBody||n.falseExpression,[...trail,tag+'=F']);reset();
      // At the join a branch assignment invalidates the previously known local origin.
      for(const arm of [n.trueBody||n.trueExpression,n.falseBody||n.falseExpression]) for(const item of walk(arm)) {
        if(item.nodeType==='Assignment' && item.leftHandSide.nodeType==='Identifier' && locals.has(item.leftHandSide.name)) {
          byName.set(item.leftHandSide.name,'?');aliases.delete(item.leftHandSide.name);
        }
      }
      return;
    }
    if (n.nodeType==='VariableDeclarationStatement') {
      visit(n.initialValue,trail);
      const d=n.declarations.length===1 && n.declarations[0];
      if (d) {
        const s=slot(n.initialValue), value=origin(n.initialValue);
        locals.add(d.name);
        types.set(d.name,d.typeName ? text(m.view,d.typeName) : d.typeDescriptions?.typeString || '');
        byName.set(d.name,value);
        if (s && d.storageLocation==='storage') aliases.set(d.name,s);
      }
      return;
    }
    if (n.nodeType==='Assignment') {
      visit(n.rightHandSide,trail);visit(n.leftHandSide,trail,n.operator==='='?'write':'both');
      const s=slot(n.leftHandSide);
      if (s) f.directions.add(s.base+'|'+n.operator);
      else if (n.leftHandSide.nodeType==='Identifier' && locals.has(n.leftHandSide.name)) {
        byName.set(n.leftHandSide.name,n.operator==='='?origin(n.rightHandSide):'?');
      }
      return;
    }
    if (n.nodeType==='UnaryOperation' && ['++','--','delete'].includes(n.operator)) {
      visit(n.subExpression,trail,n.operator==='delete'?'write':'both');
      const s=slot(n.subExpression);if(s) f.directions.add(s.base+'|'+n.operator);
      return;
    }
    if (n.nodeType==='EmitStatement') f.events.add(name(n.eventCall.expression));
    if (n.nodeType==='RevertStatement') f.guards.add('revert:'+name(n.errorCall.expression));
    if (n.nodeType==='FunctionCall') {
      const h=callable(n);
      if (['require','assert','revert'].includes(name(h))) f.guards.add(name(h)+'@'+m.key+':'+n.src);
      if (['push','pop'].includes(h.memberName) && slot(h.expression)) {
        visit(h.expression,trail,'both');n.arguments.forEach(a=>visit(a,trail));return;
      }
      recordCall(h,n.arguments,trail,false,n.expression.nodeType==='FunctionCallOptions'?n.expression:null);
      if(h.expression) visit(h.expression,trail);
      for(const a of n.arguments) visit(a,trail);
      for(const o of n.expression.options||[]) visit(o,trail);
      return;
    }
    if (n.nodeType==='MemberAccess' && n.expression?.name==='msg' && n.memberName==='sender') f.actors.add('caller='+sender);
    if (addAccess(n,mode,f)) {
      for (let base=n;base?.nodeType==='IndexAccess'||base?.nodeType==='MemberAccess';base=base.baseExpression||base.expression) {
        if (base.indexExpression) visit(base.indexExpression,trail);
      }
      return;
    }
    for (const child of nodes(n)) visit(child,trail);
  }
  bucket([]);
  for (const mod of m.node.modifiers||[]) {
    bucket([],mod).guards.add('modifier:'+name(mod.modifierName));
    recordCall(mod.modifierName,mod.arguments||[],[],true);
  }
  visit(m.node.body);
  return {buckets:[...buckets.values()].filter(b=>fields.some(k=>b.f[k].size)),choices,edges};
}
module.exports={indexSources,callerContext,summarize,merge,empty,words,params,norm,fields};
