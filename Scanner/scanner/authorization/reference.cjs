'use strict';
// Typed identities alongside the existing IR. No meaning is assigned to a user-defined name.
const {type}=require('../rules/218-model.cjs');
const {checkedOptionalReturn}=require('./optional_return.cjs');
const {verifiedTransfer,assemblyResult}=require('./checked_transfer.cjs');
const {signedTerm}=require('./signed_terms.cjs');
const {decodedAddress}=require('./calldata.cjs');
const num=s=>Number(s.split(':')[1]);
function loc(m,n) {
  const x=m.evidence(n);
  return x && [m.source(n).path,x.start_line,x.end_line,x.start_byte,x.end_byte];
}
function constant(m,n,seen=new Set()) {
  if (!n || seen.has(n.id)) return;
  seen.add(n.id);
  if (n.nodeType==='Literal' && /^(0x[0-9a-f]+|\d+)$/i.test(n.value) && !n.subdenomination)
    return BigInt(n.value).toString();
  if (n.nodeType==='MemberAccess' && n.memberName==='max' &&
      n.expression?.typeDescriptions?.typeIdentifier==='t_magic_meta_type_t_uint256' &&
      type(n)==='uint256') return ((1n<<256n)-1n).toString();
  // Solidity types exact integral rational literals, including scientific notation.
  const integral = /^t_rational_(\d{1,78})_by_1$/.exec(n.typeDescriptions?.typeIdentifier || '') ||
    /^int_const (\d{1,78})$/.exec(n.typeDescriptions?.typeString || '');
  if (n.nodeType==='Literal' && integral) return integral[1];
  const literal=n.arguments?.[0];
  if (n.nodeType==='FunctionCall' && /^t_function_keccak256_/.test(n.expression?.typeDescriptions?.typeIdentifier || '') &&
      n.arguments.length===1 && literal.nodeType==='Literal' && ['string','unicodeString','hexString'].includes(literal.kind))
    return BigInt('0x'+require('js-sha3').keccak256(Buffer.from(literal.hexValue,'hex'))).toString();
  const d=m.declarations.get(n.referencedDeclaration);
  if (d?.constant) return constant(m,d.value,seen);
}
let nextReferenceScope=0;
function references(Base) {
  return class extends Base {
    constructor(...args) {
      super(...args);
      this.referenceScope=++nextReferenceScope;
      this.nodes=[null]; this.keys=new Map(); this.outputRefs=new Map();
      this.stores=[]; this.localWrites=[]; this.accumulations=[]; this.tests={}; this.guardOrder={}; this.reads=[];
      this.sequence=0; this.numericAliases=[]; this.scalarReads=[]; this.scalarStores=[];
    }
    term(...row) {
      const key=JSON.stringify(row);
      if (!this.keys.has(key)) {
        if (this.nodes.length>=16000) {this.incomplete=true; return 0;}
        this.keys.set(key,this.nodes.length); this.nodes.push(row);
      }
      return this.keys.get(key);
    }
    tag(value,ref) {
      value.authorityScope=this.referenceScope;
      value.authorityRef=ref;
    }
    ref(v) {
      if (!v) return 0;
      if (v.authorityScope===this.referenceScope && v.authorityRef) return v.authorityRef;
      if (v.kind==='entry_sender') return this.term('caller');
      if (v.kind==='entry_value') return this.term('callValue');
      if (v.kind==='entry_contract') return this.term('self');
      if (v.kind==='entry_parameter') return this.term('arg',v.parameter_id);
      if (v.kind==='state_read') return this.term('state',v.declaration_id);
      if (v.kind==='default_value' && /^default\(uint/.test(v.text)) return this.term('num','0');
      if (v.kind==='literal' && ['true','false'].includes(v.text)) return this.term('bool',v.text==='true');
      if (v.kind==='literal' && /^\d+$/.test(v.text)) return this.term('num',v.text);
      if (v.kind==='internal_result') return this.outputRefs.get(v.return_frame) || 0;
      if (v.kind==='external_result' && v.external_frame) return this.term('external',num(v.external_frame));
      return 0;
    }
    choose(values,paths) {
      const out=super.choose(values,paths);
      if (out?.kind==='path_choice' && out.alternatives && values.length && paths && !values.includes(out)) {
        const arms=values.map((v,i)=>[this.ref(v),paths[i].map(num)]);
        if (arms.every(([v])=>v===arms[0][0])) this.tag(out,arms[0][0]);
        else if (arms.some(([v])=>v)) this.tag(out,this.term('choice',arms));
      }
      return out;
    }
    run(f,state) {
      const result=super.run(f,state);
      const shape=f.kind==='library_internal' && assemblyResult(f.decl);
      const args=shape && f.arguments.map(v=>this.ref(v));
      const ref=args && args.every(Boolean) ? this.term(shape,...args,num(f.id)) : this.ref(result.value);
      if (shape && ref && result.value) this.tag(result.value,ref);
      this.outputRefs.set(f.id,ref);
      return result;
    }
    condition(f,n,state,kind,v,...rest) {
      const key=super.condition(f,n,state,kind,v,...rest);
      this.guardOrder[num(key)]=++this.sequence;
      if (n && kind==='require') {
        const fields=[...require('../rules/73-ast.cjs').walk(n)].filter(x=>x.nodeType==='MemberAccess' && x.referencedDeclaration>0)
          .map(x=>[x.expression?.referencedDeclaration,x.referencedDeclaration]).filter(x=>x[0]>0);
        if (fields.length) (this.guardFields ||= {})[num(key)]={f:num(f.id),fields};
      }
      if (v && ['require','assert','branch'].includes(kind) && typeof rest[0]==='boolean') {
        const uses=require('./use_guards.cjs').guardUses(n,rest[0],f);
        if (uses.length) (this.useGuards ||= {})[num(key)]=uses;
      }
      if (this.ref(v)) this.tests[num(key)]=this.ref(v);
      return key;
    }
    statement(n,f,state,placeholder) {
      if (n?.nodeType==='VariableDeclarationStatement') {
        const start=this.sequence;
        const result=super.statement(n,f,state,placeholder);
        for (const d of n.declarations) if (d) (f.localStarts ||= new Map()).set(d.id,start);
        const [decl]=n.declarations;
        const ref=f.lastRefs?.get(n.initialValue?.id);
        if (decl?.storageLocation==='storage' && n.declarations.length===1 && ref && state.env.has(decl.id))
          this.tag(state.env.get(decl.id),ref);
        return result;
      }
      if (n?.nodeType!=='UncheckedBlock') return super.statement(n,f,state,placeholder);
      f.uncheckedDepth=(f.uncheckedDepth || 0)+1;
      try { return super.statement(n,f,state,placeholder); }
      finally { f.uncheckedDepth--; }
    }
    invalidateAssemblyLocals(node,state) {
      const mutating=new Set(['sstore','delegatecall','callcode']);
      if (!node.AST || [...require('../rules/73-ast.cjs').walk(node.AST)].some(n=>
          n.nodeType==='YulFunctionCall' && mutating.has(n.functionName?.name))) this.opaqueStorage=true;
      const refs=new Map((node.externalReferences || []).flatMap(r => r.declaration!==undefined ? [r] : Object.values(r))
        .map(r=>[r.src,r]));
      const bindings=[];
      for (const stmt of node.AST?.statements || []) {
        if (stmt.nodeType!=='YulAssignment' || stmt.variableNames.length!==1) {bindings.length=0; break;}
        const lhs=refs.get(stmt.variableNames[0].src), rhs=stmt.value;
        if (!lhs) continue;
        if (lhs.isSlot && rhs.nodeType==='YulIdentifier') {
          const key=this.ref(state.env.get(refs.get(rhs.src)?.declaration));
          if (this.nodes[key]?.[0]==='num') bindings.push([lhs.declaration,this.term('storageAt',this.nodes[key][1])]);
        } else if (type(this.model.declarations.get(lhs.declaration))==='address') {
          const offset=decodedAddress(rhs);
          if (offset!==undefined) bindings.push([lhs.declaration,this.term('calldataAddress',offset)]);
        }
      }
      super.invalidateAssemblyLocals(node,state);
      for (const [id,ref] of bindings) if (state.env.has(id)) this.tag(state.env.get(id),ref);
    }
    externalCall(call,...args) {
      const options=call.expression;
      if (options?.nodeType==='FunctionCallOptions' && options.names.includes('value'))
        this.explicitCallValue=true;
      return super.externalCall(call,...args);
    }
    addressOf(n,f,state) {
      if (!n) return 0;
      if (n.nodeType==='Identifier' || n.nodeType==='IdentifierPath') {
        const decl=this.model.declarations.get(n.referencedDeclaration);
        if (decl?.stateVariable) return this.term('state',decl.id);
        return this.ref(state.env.get(n.referencedDeclaration));
      }
      const value=child=>f.lastRefs?.get(child?.id) || this.addressOf(child,f,state);
      if (n.nodeType==='MemberAccess' && n.referencedDeclaration>0) {
        const parent=value(n.expression);
        return parent ? this.term('field',parent,n.referencedDeclaration) : 0;
      }
      if (n.nodeType==='IndexAccess') {
        const base=value(n.baseExpression), index=value(n.indexExpression);
        return base && index ? this.term('index',base,index) : 0;
      }
      return f.lastRefs?.get(n.id) || 0;
    }
    evaluate(n,f,state,options={}) {
      const sequence=++this.sequence;
      if (n?.nodeType==='Assignment') (f.writeStarts ||= new Map()).set(n.id,sequence);
      const v=super.evaluate(n,f,state,options);
      if (!n || !v) return v;
      const child=x=>f.lastRefs?.get(x?.id) || 0;
      let ref=this.ref(v);
      const val=constant(this.model,n);
      if (val!==undefined) ref=this.term('num',val);
      else if (n.kind==='typeConversion' && type(n)==='address' && n.arguments.length===1 &&
          this.nodes[child(n.arguments[0])]?.join(':')==='num:0') ref=child(n.arguments[0]);
      else if (n.nodeType==='MemberAccess' && n.memberName==='length' &&
          n.expression?.nodeType==='MemberAccess' && n.expression.memberName==='code' &&
          n.expression.referencedDeclaration==null && type(n.expression.expression)==='address' &&
          this.nodes[child(n.expression.expression)]?.[0]==='self') ref=this.term('runtimeCodeLength');
      else if (n.nodeType==='MemberAccess' && ['number','timestamp'].includes(n.memberName) &&
          n.expression?.typeDescriptions?.typeIdentifier==='t_magic_block')
        ref=this.term('block',n.memberName);
      else if (n.kind==='typeConversion' && n.arguments.length===1 && child(n.arguments[0]) &&
          /^uint\d*$/.test(type(n)) && /^uint\d*$/.test(type(n.arguments[0])) &&
          type(n)!==type(n.arguments[0])) ref=this.term('uintCast',type(n),child(n.arguments[0]));
      else if (n.nodeType==='IndexAccess' && child(n.baseExpression) && child(n.indexExpression))
        ref=this.term('index',child(n.baseExpression),child(n.indexExpression));
      else if (n.nodeType==='MemberAccess' && !ref && n.referencedDeclaration>0 && child(n.expression))
        ref=this.term('field',child(n.expression),n.referencedDeclaration);
      else if (n.nodeType==='BinaryOperation' && !n.function && child(n.leftExpression) && child(n.rightExpression))
        ref=this.term('op',n.operator,type(n.commonType?.typeString ? {typeDescriptions:n.commonType} : n.leftExpression),child(n.leftExpression),child(n.rightExpression),!!f.uncheckedDepth);
      else if (n.nodeType==='UnaryOperation' && n.operator==='!' && child(n.subExpression))
        ref=this.term('not',child(n.subExpression));
      else if (n.kind==='typeConversion' && n.arguments.length===1 && type(n)===type(n.arguments[0])) ref=child(n.arguments[0]);
      else if (n.kind==='typeConversion' && n.arguments.length===1 && /^contract /.test(type(n)) && type(n.arguments[0])==='address') ref=child(n.arguments[0]);
      // A single evaluated address can be reused by the caller even when the
      // callee's representation is opaque. Two invocations have different frames.
      if (!ref && n.kind==='functionCall' && v.kind==='internal_result' && v.return_frame &&
          ['address','address payable'].includes(type(n))) ref=this.term('addressResult',num(v.return_frame));
      if (!ref && n.nodeType==='MemberAccess' && n.memberName==='length' && child(n.expression))
        ref=this.term('length',child(n.expression));
      if (!ref && n.nodeType==='MemberAccess' && type(n)==='address' &&
          this.model.declarations.get(n.expression.referencedDeclaration)?.storageLocation==='memory')
        ref=this.term('localField',num(f.id),n.expression.referencedDeclaration,n.referencedDeclaration);
      if (!ref && n.nodeType==='MemberAccess' && /^uint\d+$/.test(type(n)) && n.referencedDeclaration>0)
        ref=this.term('unknownIndex',num(f.id),n.id);
      const signed=val===undefined && signedTerm(this.model,n,child,(...args)=>this.term(...args),f.host,sequence);
      if (signed) ref=signed;
      if (ref) this.tag(v,ref);
      (f.lastRefs ||= new Map()).set(n.id,ref);
      if (['IndexAccess','MemberAccess'].includes(n.nodeType) && ref && ['index','field'].includes(this.nodes[ref][0]) && !options.silent && !f.candidate && !this.incomplete)
        this.reads.push({ref,seq:sequence,c:state.guards.map(num),at:loc(this.model,n),f:num(f.id)});
      if (n.nodeType==='Identifier' && state.env.has(n.referencedDeclaration) && /^uint\d*$/.test(type(n))
          && v.origins?.some(o=>o.startsWith('state:')) && !options.silent && !f.candidate)
        this.numericAliases.push([sequence,f.localStarts?.get(n.referencedDeclaration) ?? 0]);
      if (n.nodeType==='Identifier' && ref && this.nodes[ref][0]==='state' &&
          /^uint\d*$/.test(type(n)) && !options.silent && !f.candidate && !this.incomplete)
        this.scalarReads.push({ref,seq:sequence,at:loc(this.model,n),f:num(f.id)});
      return v;
    }
    write(target,n,f,state,v,op,delta) {
      const seq=++this.sequence;
      const prior=this.ref(state.env.get(target?.referencedDeclaration));
      const before=this.addressOf(target,f,state);
      let root=target;
      while (root?.baseExpression || root?.expression) root=root.baseExpression || root.expression;
      const rootId=root?.referencedDeclaration;
      const persistent=this.model.declarations.get(rootId)?.storageLocation==='storage' && this.ref(state.env.get(rootId));
      super.write(target,n,f,state,v,op,delta);
      // A field assignment mutates the pointee; it cannot rebind a storage reference.
      if (target!==root && persistent && state.env.has(rootId)) this.tag(state.env.get(rootId),persistent);
      if (target?.nodeType==='Identifier' && state.env.has(target.referencedDeclaration) && n.nodeType==='Assignment') {
        const rhs=this.ref(v);
        const actual = n.operator==='=' ? rhs : prior && rhs && ['+=','-='].includes(n.operator)
          ? this.term('op',n.operator[0],type(target),prior,rhs) : 0;
        if (actual) this.tag(state.env.get(target.referencedDeclaration),actual);
      }
      if (f.candidate || !target || this.incomplete) return;
      if (target.nodeType==='MemberAccess' && this.model.declarations.get(target.expression.referencedDeclaration)?.storageLocation==='memory')
        this.localWrites.push({base:target.expression.referencedDeclaration,field:target.referencedDeclaration,seq,f:num(f.id)});
      const operand=this.ref(delta);
      if (operand && op==='+=' && target.nodeType==='MemberAccess' && target.referencedDeclaration>0)
        this.accumulations.push({ref:operand,field:target.referencedDeclaration,base:target.expression.referencedDeclaration,c:state.guards.map(num),seq,f:num(f.id),at:loc(this.model,n)});
      const ref=before || this.addressOf(target,f,state);
      if (ref && this.nodes[ref][0]==='state' && target.nodeType==='Identifier' && /^uint\d*$/.test(type(target)))
        this.scalarStores.push({ref,value:this.ref(v),operand,op,c:state.guards.map(num),seq,f:num(f.id),at:loc(this.model,n)});
      if (!ref || !['field','index'].includes(this.nodes[ref][0])) return;
      const base=target.baseExpression || target.expression;
      const declaration=this.model.declarations.get(rootId);
      if (!declaration?.stateVariable && declaration?.storageLocation!=='storage' &&
          !/\bstorage\b/.test(base?.typeDescriptions?.typeString || '')) return;
      this.stores.push({ref,start:f.writeStarts?.get(n.id),value:this.ref(v),op,syntax:n.operator,unchecked:!!f.uncheckedDepth,operand:this.ref(delta),c:state.guards.map(num),seq,f:num(f.id),at:loc(this.model,n)});
    }
    effect(f,n,state,fields,confidence) {
      const row=super.effect(f,n,state,fields,confidence);
      row.authoritySequence=++this.sequence;
      return row;
    }
    unknown(frame,node,state,reason,...rest) {
      const before = this.unresolved.length;
      super.unknown(frame,node,state,reason,...rest);
      if (this.unresolved.length > before) this.unresolved[before].afterSequence = this.sequence;
    }
    observation(raw) {
      if (this.incomplete) return {limit:'reference term limit'};
      const effects={};
      for (const [i,e] of raw.effects.entries()) {
        const decl=this.model.declarations.get(raw.frames[num(e.frame)-1]?.declaration?.id);
        if (!e.storage && !e.arguments && !e.from) continue;
        const frame=raw.frames[num(e.frame)-1];
        const wrapper=e.from && frame?.kind==='library_internal' && verifiedTransfer(decl);
        const abi=wrapper==='pull' ? [e.asset,e.from,e.to,e.amount] : [e.asset,e.to,e.amount];
        const checkedWrapper=wrapper && abi.length===frame.arguments.length &&
          abi.every((v,k)=>this.ref(v) && this.ref(v)===this.ref(frame.arguments[k])) &&
          (wrapper==='pull' || this.nodes[this.ref(e.from)]?.[0]==='self');
        const checkedBytes=e.kind==='asset_transfer_intent' && e.family==='erc20' &&
          checkedOptionalReturn(this.model,raw,frame);
        effects[i]={...(checkedBytes && {checkedBytes}),...(checkedWrapper && {checkedWrapper:wrapper}),seq:e.authoritySequence,from:this.ref(e.from),to:this.ref(e.to),asset:this.ref(e.asset),
          quantity:this.ref(e.amount || e.third_argument || e.token_id || e.quantity || e.amount_or_token_id),args:(e.arguments||[]).map(v=>this.ref(v)),
          target:this.ref(e.target),value:this.ref(e.value),mutability:decl?.stateMutability,
          ...(e.from && decl?.returnParameters?.parameters?.length===1 &&
              type(decl.returnParameters.parameters[0])==='bool' && {booleanReturn:true}),
          ...(e.from && decl?.returnParameters?.parameters?.length===0 && {voidReturn:true})};
      }
      const gaps=raw.unresolved.map(x=>({reason:x.reason,after:x.afterSequence,frame:num(x.frame)}));
      const timed=new Set(raw.effects.filter(e=>e.authoritySequence).map(e=>e.id));
      // Derived summaries introduce no second execution. All of their underlying
      // writes must already have observation timestamps.
      const effectOrder=raw.effects.map(e=>e.authoritySequence ||
        (e.basis_effects?.length && e.basis_effects.every(id=>timed.has(id)) ? 0 : null));
      return {terms:this.nodes,effectOrder,tests:this.tests,useGuards:this.useGuards || {},guardOrder:this.guardOrder,guardFields:this.guardFields || {},reads:this.reads,scalarReads:this.scalarReads,numericAliases:this.numericAliases,scalarStores:this.scalarStores,stores:this.stores,localWrites:this.localWrites,accumulations:this.accumulations,effects,gaps,
        ...(this.opaqueStorage && {opaqueStorage:true}), ...(this.explicitCallValue && {explicitCallValue:true})};
    }
  };
}
module.exports={references};
