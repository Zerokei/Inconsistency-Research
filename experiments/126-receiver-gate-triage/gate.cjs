'use strict';
const {walk} = require('../73-smt-path-feasibility/ast.cjs');
const {makeGate:makePrevious} = require('../124-receiver-caller-gate/gate.cjs');
const type = n => n?.typeDescriptions?.typeString || '';
const builtin = (n,name) => n?.nodeType==='Identifier' && n.name===name &&
  (n.referencedDeclaration<0 || n.referencedDeclaration>=2**31);
const simple = n => ['Identifier','Literal'].includes(n?.nodeType);
const addr = n => /^(address( payable)?|contract [\w.]+)$/.test(type(n));
const sender = n => n?.memberName==='sender' && builtin(n.expression,'msg');
const callName = (n,name) => n?.nodeType==='YulFunctionCall' && n.functionName.name===name;
const zero = n => n?.nodeType==='Literal' && (n.value==='0' || n.value==='false');

function analyzer(view,chain) {
  const members=chain.flatMap(c=>c.nodes);
  const methods=members.filter(n=>['FunctionDefinition','ModifierDefinition'].includes(n.nodeType));
  const local=new Map(members.map(n=>[n.id,n]));
  const routines=new Map(view.tree.nodes.flatMap(c=>c.nodes||[]).map(n=>[n.id,n]));
  const libraryMethods=new Set(view.tree.nodes.filter(c=>c.contractKind==='library').flatMap(c=>c.nodes));
  function isolatedLibraryCall(call,seen=new Set()) {
    const fn=routines.get(call.expression.referencedDeclaration);
    if(!libraryMethods.has(fn) || seen.has(fn) || seen.size>8 || !fn.body || fn.modifiers.length ||
        !['internal','private'].includes(fn.visibility)) return false;
    for(const n of walk(fn)) {
      if(n.storageLocation==='storage' || /\bstorage (?:ref|pointer)\b/.test(type(n))) return false;
      if(n.nodeType==='InlineAssembly' && (fn.stateMutability!=='pure' || !n.AST)) return false;
      if(n.nodeType==='YulFunctionCall' &&
          /^(?:sstore|tstore|delegatecall|callcode|verbatim_.*)$/.test(n.functionName.name)) return false;
      if(n.nodeType==='FunctionCall') {
        const t=n.expression.typeDescriptions?.typeIdentifier||'';
        if(/delegatecall|barecallcode/.test(t) ||
            (t.startsWith('t_function_internal') && !isolatedLibraryCall(n,new Set([...seen,fn])))) return false;
      }
    }
    return true;
  }
  const location=n=>{
    const {path,startLine,endLine}=view.location(n);
    return {path,startLine,endLine};
  };
  function resolve(head) {
    if (!['Identifier','IdentifierPath'].includes(head?.nodeType)) return;
    const target=local.get(head.referencedDeclaration);
    if (!target?.body) return;
    if(target.visibility==='private') return target;
    const named=methods.filter(m=>m.nodeType===target.nodeType && m.name===target.name);
    if(named.length===1) return target;
    // Follow only overrides whose compiler links lead back to the static target.
    const overrides=new Set([target.id]);
    for(const m of [...named].reverse()) {
      if ([...(m.baseFunctions||[]),...(m.baseModifiers||[])].some(id=>overrides.has(id))) overrides.add(m.id);
    }
    if(named.every(m=>overrides.has(m.id))) return named[0];
    if(named[0]===target) return target;
  }
  function value(n,depth=0) {
    if(!n || depth>7) return;
    if(n.nodeType!=='FunctionCall') return n;
    if(n.kind==='typeConversion' && n.arguments.length===1 && addr(n) && addr(n.arguments[0]))
      return value(n.arguments[0],depth+1);
    const fn=resolve(n.expression);
    if(n.arguments.length || !fn || fn.modifiers.length) return;
    const body=fn.body.statements;
    if(body.length===1 && body[0].nodeType==='Return') return value(body[0].expression,depth+1);
  }
  function key(n) {
    if(n?.nodeType!=='IndexAccess' || !sender(value(n.indexExpression))) return;
    const field=local.get(n.baseExpression.referencedDeclaration);
    if(field?.stateVariable && field.typeName.nodeType==='Mapping') return field;
  }
  function condition(n,truth) {
    n=value(n);
    if(n?.operator==='!' && !n.function) return condition(n.subExpression,!truth);
    if(n?.nodeType==='BinaryOperation' && !n.function) {
      if(n.operator===(truth?'==':'!=')) {
        const left=value(n.leftExpression), right=value(n.rightExpression);
        for(const [a,b] of [[left,right],[right,left]]) {
          const field=local.get(b?.referencedDeclaration);
          if(sender(a) && b?.nodeType==='Identifier' && field?.stateVariable && addr(field))
            return {kind:'address',field};
          if(key(a) && b?.nodeType==='Literal' && ((/^uint/.test(type(a)) && b.value==='1') ||
              (type(a)==='bool' && b.value==='true'))) return {kind:'membership',field:key(a)};
        }
      }
    }
    if(truth && n && type(n)==='bool' && key(n)) return {kind:'membership',field:key(n)};
  }
  function assemblyCheck(stmt) {
    const y=stmt.AST?.statements?.[0];
    if(y?.nodeType!=='YulIf' || !callName(y.condition,'iszero')) return;
    const eq=y.condition.arguments[0];
    if(!callName(eq,'eq')) return;
    const load=eq.arguments.find(arg=>callName(arg,'sload'));
    if(!load || !eq.arguments.some(arg=>callName(arg,'caller'))) return;
    let slot=load.arguments[0];
    if(callName(slot,'not')) slot=slot.arguments[0];
    const constant=local.get(stmt.externalReferences?.find(ref=>ref.src===slot.src)?.declaration);
    if(slot.nodeType!=='YulLiteral' && !(slot.nodeType==='YulIdentifier' && constant?.constant)) return;
    const body=y.body.statements;
    if(!callName(body.at(-1)?.expression,'revert') || !body.every((s,i)=>
      callName(s.expression,i===body.length-1?'revert':'mstore') &&
      s.expression.arguments.every(a=>a.nodeType==='YulLiteral'))) return;
    return {kind:'storage_slot_address',field:constant,site:location(stmt)};
  }
  function readonlyExpression(n,depth=0) {
    if(!n || depth>8) return false;
    if(simple(n)) return true;
    if(n.nodeType==='UnaryOperation') return n.operator==='!' && !n.function && readonlyExpression(n.subExpression,depth+1);
    if(n.nodeType==='BinaryOperation') return !n.function && readonlyExpression(n.leftExpression,depth+1) &&
      readonlyExpression(n.rightExpression,depth+1);
    if(n.nodeType==='FunctionCall') {
      if(builtin(n.expression,'require') || builtin(n.expression,'assert'))
        return n.arguments.every(a=>readonlyExpression(a,depth+1));
      const fn=resolve(n.expression);
      return !n.arguments.length && fn && !fn.modifiers.length && ['view','pure'].includes(fn.stateMutability) &&
        fn.body.statements.every(s=>['Return','ExpressionStatement'].includes(s.nodeType) &&
          readonlyExpression(s.expression,depth+1));
    }
    return false;
  }
  function transparent(mod) {
    const list=mod.body.statements;
    return list.filter(s=>s.nodeType==='PlaceholderStatement').length===1 &&
      list.every(s=>s.nodeType==='PlaceholderStatement' ||
        (s.nodeType==='ExpressionStatement' && readonlyExpression(s.expression)));
  }
  function guard(m,depth=0) {
    if(!m || depth>8) return;
    if((m.modifiers||[]).some(mod=>(mod.arguments||[]).some(n=>!simple(n)))) return;
    for(const invocation of m.modifiers||[]) {
      const mod=resolve(invocation.modifierName);
      if(!mod || mod.nodeType!=='ModifierDefinition' || invocation.arguments?.length) return;
      const found=guard(mod,depth+1);
      if(found) return found;
      if(!transparent(mod)) return;
    }
    for(const s of m.body.statements) {
      const e=s.expression;
      let check;
      if(s.nodeType==='InlineAssembly') return assemblyCheck(s);
      if(s.nodeType==='IfStatement' && !s.falseBody) {
        const b=s.trueBody.nodeType==='Block' && s.trueBody.statements.length===1 ? s.trueBody.statements[0] : s.trueBody;
        if(b.nodeType==='RevertStatement' || builtin(b.expression?.expression,'revert')) check=condition(s.condition,false);
      }
      if(s.nodeType==='ExpressionStatement' && e?.nodeType==='FunctionCall') {
        if((builtin(e.expression,'require') || builtin(e.expression,'assert')) && e.arguments.slice(1).every(simple))
          check=condition(e.arguments[0],true);
        else if(!e.arguments.length) {
          const found=guard(resolve(e.expression),depth+1);
          if(found) return found;
        }
      }
      if(check) return {...check,site:location(s)};
      if(s.nodeType!=='ExpressionStatement' || !readonlyExpression(e)) return;
    }
  }
  const fieldFacts=new Map();
  let exposed;
  function publicWritePath(method) {
    if(!exposed) {
      exposed=new Set();
      const visit=m=>{
        if(!m?.body || exposed.has(m) || guard(m)) return;
        exposed.add(m);
        for(const n of walk(m.body)) if(n.nodeType==='FunctionCall') visit(resolve(n.expression));
      };
      for(const m of methods) if(m.kind!=='constructor' && !m.isConstructor &&
          ['public','external'].includes(m.visibility)) visit(m);
    }
    return exposed.has(method);
  }
  function configuration(field) {
    if(!field) return {};
    if(fieldFacts.has(field)) return fieldFacts.get(field);
    const facts={writers:[],open:[],closedRole:false};
    fieldFacts.set(field,facts);
    let complete=field.typeName.nodeType==='Mapping' && addr(field.typeName.keyType) &&
      /^(bool|uint\d+)$/.test(type(field.typeName.valueType));
    let seeded=false;
    for(const m of methods.filter(m=>m.body)) {
      const nodes=[...walk(m)];
      const parents=new Map();
      for(const n of nodes) for(const c of Object.values(n).flat()) if(c?.nodeType) parents.set(c,n);
      for(const n of nodes) {
        if(n.nodeType==='InlineAssembly') complete=false;
        if(n.nodeType==='FunctionCall') {
          const t=n.expression?.typeDescriptions?.typeIdentifier || '';
          // Inspect library bodies before treating them as isolated from the
          // receiver's role storage. Ordinary external CALL uses another store.
          if(/delegatecall|barecallcode/.test(t) || /\bstorage (?:ref|pointer)\b/.test(type(n)) ||
            (t.startsWith('t_function_internal') &&
            local.get(n.expression.referencedDeclaration)?.nodeType!=='FunctionDefinition' &&
            !isolatedLibraryCall(n)))
            complete=false;
        }
        if(n.referencedDeclaration!==field.id) continue;
        const p=parents.get(n);
        let top=p?.nodeType==='IndexAccess' && p.baseExpression===n ? p : n;
        let use=parents.get(top);
        if(use?.nodeType==='Assignment' && use.leftHandSide===top) {
          const writer=location(use);
          facts.writers.push(writer);
          const ctor=m.kind==='constructor' || m.isConstructor;
          const rhs=use.rightHandSide;
          const guarded=guard(m);
          if(!ctor && !zero(rhs) && publicWritePath(m))
            facts.open.push(writer);
          const bit=rhs.nodeType==='Literal' && ['0','1','true','false'].includes(rhs.value);
          if(top===n || use.operator!=='=' || !bit || (!ctor && !zero(rhs) && guarded?.field!==field)) complete=false;
          if(ctor && bit && !zero(rhs)) seeded=true;
        } else if(top===n || use?.nodeType!=='BinaryOperation' || !['==','!='].includes(use.operator)) complete=false;
      }
    }
    facts.closedRole=complete && seeded;
    return facts;
  }
  return {guard,configuration,members,location};
}

function makeGate(views) {
  const prior=makePrevious(views), cache=new Map();
  return row=>{
    const old=prior(row);
    if(old.lane==='defer') return {...old,tier:'verified'};
    const v=views.find(v=>v.path===row.entry.path && v.path===row.receiverDeclaration.path && v.mode==='typed');
    const contracts=v?.tree.nodes.filter(n=>n.nodeType==='ContractDefinition')||[];
    const rc=contracts.find(n=>n.name===row.receiver && v.location(n).start===row.receiverDeclaration.start);
    const chain=rc?.linearizedBaseContracts?.map(id=>contracts.find(c=>c.id===id));
    let found, facts;
    if(chain?.length && chain.every(Boolean) && rc.contractKind==='contract' && v.production(rc)) {
      if(!cache.has(rc)) cache.set(rc,analyzer(v,chain));
      const a=cache.get(rc);
      const m=a.members.find(n=>n.nodeType==='FunctionDefinition' && n.body && v.location(n).start===row.entry.start &&
        v.location(n).end===row.entry.end && ['public','external'].includes(n.visibility) && v.production(n));
      const shadow=m && chain.slice(0,chain.findIndex(c=>c.nodes.includes(m))).some(c=>c.nodes.some(n=>
        n.nodeType==='FunctionDefinition' && n.name===m.name));
      if(m && !shadow) {
        found=a.guard(m);
        const field=found?.field || (old.authority && a.members.find(n=>n.stateVariable &&
          n.name===old.authority.field && a.location(n).startLine===old.authority.declaration.startLine));
        facts=a.configuration(field);
      }
    }
    if(!old.authority && !found) return {...old,tier:'primary'};
    const authority=old.authority || {kind:found.kind,field:found.field?.name,check:found.site};
    if(facts?.open?.length) return {lane:'review',tier:'primary',reason:'potential_public_authority_writer',authority,writers:facts.open};
    if(found?.kind==='membership' && facts?.closedRole)
      return {lane:'defer',tier:'verified_nonmember',reason:'constructor_seeded_closed_membership',authority,writers:facts.writers};
    return {lane:'secondary',tier:'configuration_review',reason:'caller_gate_observed',authority,configuration:old.reason};
  };
}
module.exports={makeGate};
