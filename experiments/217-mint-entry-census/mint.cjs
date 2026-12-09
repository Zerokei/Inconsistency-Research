'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {walk,callable,sha,selectVersion} = require('../73-smt-path-feasibility/ast.cjs');
const {frontend} = require('../215-entitlement-credit/frontend.cjs');
const {root} = require('../75-authority-slot-writes/source.cjs');

const type = n => (n?.typeDescriptions?.typeString || '').replace(/ (memory|storage|calldata)( ref| pointer)?/g,'');
const sig = f => f.name+'('+f.parameters.parameters.map(type).join(',')+')';
const roleName = /owner|admin|minter|miner|operator|govern|issu[e]?r|manager|controller|authority|router|factory|guardian|bridge|vault|master/i;

function inspect(unit, baseline) {
  const bytes=fs.readFileSync(path.join(root,unit.path));
  assert.equal(sha(bytes),unit.sha);
  const views=frontend(unit,bytes,unit.version || selectVersion(bytes.toString()));
  const main=views.find(v=>v.sha===unit.sha);
  const byId=new Map(views.flatMap(v=>[...walk(v.tree)].map(n=>[n.id,n])));
  const parent=new Map(views.flatMap(v=>v.tree.nodes.filter(c=>c.nodeType==='ContractDefinition')
    .flatMap(c=>c.nodes.map(n=>[n.id,c]))));
  const ref=n=>byId.get(n?.referencedDeclaration);
  const rawSender=n=>n?.memberName==='sender' && n.expression?.name==='msg';
  const sender=n=>rawSender(n) || (n?.nodeType==='FunctionCall' &&
    n.expression?.name==='_msgSender' && [...walk(ref(n.expression)?.body)].some(x=>rawSender(x)));
  const isRoleSlot=n=>ref(n)?.stateVariable && roleName.test(ref(n).name);
  function principal(n) {
    if(isRoleSlot(n)) return true;
    if(n?.nodeType!=='FunctionCall' || n.arguments.length || !roleName.test(n.expression.name||'')) return false;
    return [...walk(ref(n.expression)?.body)].some(r=>r.nodeType==='Return' && isRoleSlot(r.expression));
  }
  function identity(n) {
    if(!n) return false;
    if(n.operator==='&&') return identity(n.leftExpression)||identity(n.rightExpression);
    if(n.operator==='==') {
      const a=n.leftExpression,b=n.rightExpression;
      return (sender(a)&&principal(b)) || (sender(b)&&principal(a)) ||
        (a.value==='true'&&identity(b)) || (b.value==='true'&&identity(a));
    }
    if(n.nodeType==='IndexAccess') return isRoleSlot(n.baseExpression)&&sender(n.indexExpression);
    if(n.nodeType==='FunctionCall' && (n.expression.name||n.expression.memberName)==='hasRole') {
      return n.arguments.length===2 && sender(n.arguments[1]) && ref(n.arguments[0])?.stateVariable;
    }
    return false;
  }
  function prefixGate(f,seen=new Set()) {
    if(!f?.body || seen.has(f.id)) return false;
    seen=new Set([...seen,f.id]);
    for(const m of f.modifiers||[]) if(prefixGate(ref(m.modifierName),seen)) return true;
    for(const s of f.body.statements) {
      const call=s.expression;
      if(s.nodeType==='ExpressionStatement' && call?.nodeType==='FunctionCall') {
        const e=callable(call);
        if(e.name==='require'||e.name==='assert') {
          if(identity(call.arguments[0])) return true;
          continue;
        }
        if(e.nodeType==='Identifier' && prefixGate(ref(e),seen)) return true;
      }
      if(s.nodeType==='IfStatement' && !s.falseBody) {
        const branch=s.trueBody.nodeType==='Block'?s.trueBody.statements:[s.trueBody];
        const cond=s.condition;
        if(branch.length===1 && (branch[0].nodeType==='RevertStatement'||branch[0].expression?.expression?.name==='revert') &&
          ((cond.operator==='!'&&identity(cond.subExpression)) ||
           (cond.operator==='!='&&identity({...cond,operator:'=='})))) return true;
      }
      break;
    }
    return false;
  }
  function writesSupply(f) {
    return [...walk(f.body)].some(n=>{
      const lhs=n.leftHandSide||n.subExpression;
      if(!ref(lhs)?.stateVariable || !/^_*totalSupply$/i.test(ref(lhs).name)) return false;
      if(n.operator==='++'||n.operator==='+=') return true;
      const v=n.rightHandSide;
      return n.operator==='=' && v?.operator!=='-' && v?.expression?.memberName!=='sub' &&
        v?.value!=='0' && v?.referencedDeclaration!==lhs.referencedDeclaration;
    });
  }
  function dependent(node,taints) {
    return [...walk(node)].some(t=>sender(t)||taints.has(t.referencedDeclaration));
  }
  return baseline.candidates.map(entry=>{
    const host=main.tree.nodes.find(n=>n.name===entry.host && n.nodeType==='ContractDefinition');
    const methods=new Map();
    for(const base of host.linearizedBaseContracts) for(const f of byId.get(base).nodes) {
      if(f.nodeType==='FunctionDefinition'&&f.body&&!methods.has(sig(f))) methods.set(sig(f),f);
    }
    const outer=methods.get(entry.signature);
    const effects=new Map();
    for(const effect of entry.effects) {
      const id=Number(effect.document.split(':').at(-1));
      if(!effects.has(id)) effects.set(id,[]);
      effects.get(id).push(effect);
    }
    const seen=new Set(), local=new Set(), external=[];
    const stack=[[outer,false,outer.parameters.parameters.map(()=>true)]];
    while(stack.length) {
      const [f,prior,bits]=stack.pop();
      const gated=prior||prefixGate(f);
      const state=[f.id,+gated,bits.map(Number).join('')].join(':');
      if(seen.has(state)) continue;
      seen.add(state);
      const taints=new Set(f.parameters.parameters.filter((_,i)=>bits[i]).map(n=>n.id));
      // May-dependence through local assignments, including loop-carried values.
      const body=[...walk(f.body)];
      let changed;
      do {
        const before=taints.size;
        for(const n of body) {
          if(n.nodeType==='VariableDeclarationStatement'&&dependent(n.initialValue,taints)) {
            for(const v of n.declarations) if(v) taints.add(v.id);
          } else if(n.nodeType==='Assignment' && dependent(n.rightHandSide,taints) &&
                    n.leftHandSide.nodeType==='Identifier' && !ref(n.leftHandSide)?.stateVariable) {
            taints.add(n.leftHandSide.referencedDeclaration);
          }
        }
        changed=before!==taints.size;
      } while(changed);
      for(const w of effects.get(f.id)||[]) {
        if(w.kind==='issuance_event_with_storage_write'||(w.kind==='balance'&&writesSupply(f))) {
          local.add(gated?'gated':'open');
        }
      }
      for(const m of f.modifiers||[]) {
        const dest=ref(m.modifierName);
        if(dest?.body) stack.push([dest,gated,(m.arguments||[]).map(n=>dependent(n,taints))]);
      }
      for(const n of body.filter(n=>n.nodeType==='FunctionCall')) {
        const e=callable(n);
        let dest=ref(e);
        if(dest?.nodeType!=='FunctionDefinition') continue;
        const args=n.arguments.map(a=>dependent(a,taints));
        const member=e.nodeType==='MemberAccess';
        const lib=parent.get(dest.id)?.contractKind==='library';
        const crosses=member&&e.expression.name!=='super'&&!lib&&!e.typeDescriptions?.typeIdentifier?.includes('internal');
        if(crosses) {
          if(!gated && args.some(Boolean) && e.expression.name!=='this' && /^mint\(address,uint[0-9]*\)$/.test(sig(dest)) &&
              (effects.get(f.id)||[]).some(x=>x.kind==='external_issuance')) {
            external.push({signature:sig(dest),receiver:type(e.expression).replace(/^contract /,''),parameters:args});
          }
        } else {
          if(!member && dest.virtual) dest=methods.get(sig(dest))||dest;
          if(lib && member && dest.parameters.parameters.length===args.length+1) args.unshift(dependent(e.expression,taints));
          if(dest.body) stack.push([dest,gated,args]);
        }
      }
    }
    const bases=host.linearizedBaseContracts.map(id=>byId.get(id).name);
    return {host:entry.host,signature:entry.signature,line:entry.line,bases,local:[...local].sort(),external};
  });
}
const {unit,baseline}=JSON.parse(fs.readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify(inspect(unit,baseline)));
