'use strict';
const {type, formals} = require('../rules/218-model.cjs');
const {walk} = require('../rules/73-ast.cjs');

// Only send a helper in isolation when its body is closed over its own locals.
function closedArithmetic(fn) {
  if (!fn?.body || fn.stateMutability!=='pure' || fn.modifiers?.length ||
      formals(fn).length!==2 || !formals(fn).every(p=>type(p)==='uint256') ||
      fn.returnParameters.parameters.length!==1 || type(fn.returnParameters.parameters[0])!=='uint256') return false;
  const nodes=[...walk(fn.body)];
  const locals=new Set([...formals(fn),...fn.returnParameters.parameters,
    ...nodes.filter(n=>n.nodeType==='VariableDeclaration')].map(n=>n.id));
  return nodes.every(n=>!['InlineAssembly','MemberAccess','FunctionCall','NewExpression','IndexAccess'].includes(n.nodeType) &&
    !n.function && (n.nodeType!=='Identifier' || locals.has(n.referencedDeclaration)));
}

// Follow the account quantity returned by the public view. A deduction and a
// denominator do not identify the account's transferable unit balance.
function balanceSlot(model, host, extract) {
  const fn = model.method(host,'balanceOf(address)');
  if (!fn?.body || !['view','pure'].includes(fn.stateMutability) && !fn.constant ||
      fn.returnParameters.parameters.length !== 1 || type(fn.returnParameters.parameters[0]) !== 'uint256') return;
  const {engine,raw} = extract(fn);
  if (engine.incomplete || raw.bounds.truncated || raw.unresolved.length ||
      raw.frames.some(f=>!['entry','internal','library_internal','modifier'].includes(f.kind))) return;
  const terms=engine.nodes, parameter='parameter:'+formals(fn)[0].id;
  function roots(ref) {
    const n=terms[ref];
    if (!n) return null;
    if (n[0]==='num' || n[0]==='arg') return new Set();
    if (n[0]==='state') return new Set([n[1]]);
    const children=n[0]==='index' ? n.slice(1) : n[0]==='op' ? n.slice(3,5) : null;
    if (!children) return null;
    const deps=children.map(roots);
    return deps.every(Boolean) ? new Set(deps.flatMap(r=>[...r])) : null;
  }
  function positive(ref) {
    const n=terms[ref];
    if (!n) return;
    if (n[0]==='index' && terms[n[1]]?.[0]==='state' && terms[n[2]]?.[0]==='arg' && terms[n[2]][1]===parameter)
      return terms[n[1]][1];
    if (n[0]==='choice') {
      const slots=n[1].map(([v])=>positive(v));
      return slots.length && slots.every(s=>s===slots[0]) ? slots[0] : undefined;
    }
    if (n[0]==='op' && ['-','/'].includes(n[1])) {
      const slot=positive(n[3]), other=roots(n[4]);
      if (slot && other && !other.has(slot)) return slot;
    }
  }
  return positive(engine.outputRefs.get(raw.entry.frame));
}

// Keep this extra projection local. Other analyses retain their normal term identities.
function snapshotReferences(Base) {
  return class extends Base {
    constructor(...args) { super(...args); this.versions=new Map(); this.opaque=0; this.helpers=new Map(); }
    run(f,state) {
      const result=super.run(f,state);
      if (['internal','library_internal'].includes(f.kind) && result.success && f.arguments.length===2) {
        const args=f.arguments.map(a=>this.ref(a));
        if (args.some(ref=>this.nodes[ref]?.[0]==='snapshot') && closedArithmetic(f.decl))
          this.helpers.set(f.id,{frame:Number(f.id.split(':')[1]),args});
      }
      return result;
    }
    condition(f,n,state,kind,v,holds,...rest) {
      const id=super.condition(f,n,state,kind,v,holds,...rest);
      (this.guardEpochs ||= {})[Number(id.split(':')[1])] = this.opaque;
      const previous=this.branchObservation;
      this.branchObservation=null;
      if (['branch','short_circuit'].includes(kind)) {
        const index=Number(id.split(':')[1]);
        if (previous && previous.state===state && previous.f===f && previous.n===n &&
            previous.v===v && previous.holds!==holds && previous.kind===kind) {
          (this.oppositeBranches ||= {})[index]=previous.index;
          this.oppositeBranches[previous.index]=index;
        } else this.branchObservation={state,f,n,v,holds,kind,index};
      }
      return id;
    }
    observation(raw) {
      return {...super.observation(raw),oppositeBranches:this.oppositeBranches || {},guardEpochs:this.guardEpochs || {}};
    }
    root(ref) {
      let n=this.nodes[ref];
      while (n && ['index','field'].includes(n[0])) n=this.nodes[n[1]];
      return n?.[0]==='state' ? n[1] : null;
    }
    snapshot(ref) {
      const slot=this.root(ref);
      return slot==null ? 0 : this.term('snapshot',ref,this.versions.get(slot)?.at(-1)||0,this.opaque);
    }
    evaluate(n,f,state,options) {
      const start=this.reads.length;
      const v=super.evaluate(n,f,state,options);
      if (!v || !n || !/^uint\d+$/.test(type(n))) return v;
      // solc resolves constant integer expressions before an explicit uintN cast.
      if (n.kind==='typeConversion' && n.arguments.length===1) {
        const literal=/^int_const (-?\d+)$/.exec(type(n.arguments[0]));
        if (literal) {
          const bits=Number(type(n).slice(4));
          const value=BigInt.asUintN(bits,BigInt(literal[1]));
          const ref=this.term('num',value.toString());
          this.tag(v,ref); f.lastRefs.set(n.id,ref);
        }
        return v;
      }
      // A local alias keeps its observation until it is assigned again.
      if (n.nodeType==='Identifier' && !this.model.declarations.get(n.referencedDeclaration)?.stateVariable) return v;
      if (!['Identifier','IndexAccess','MemberAccess'].includes(n.nodeType)) return v;
      const cell=this.ref(v), ref=this.snapshot(cell);
      if (ref) {
        this.tag(v,ref); f.lastRefs.set(n.id,ref);
        const read=this.reads.at(-1);
        if (this.reads.length>start && read.ref===cell) read.snapshot=ref;
      }
      return v;
    }
    write(target,n,f,state,v,op,delta) {
      const before=this.sequence, opaque=this.opaque;
      const start=this.stores.length;
      super.write(target,n,f,state,v,op,delta);
      if (this.stores.length===start+1) {
        const store=this.stores[start], slot=this.root(store.ref);
        const helper=this.helpers.get(v?.return_frame);
        if (helper) store.helper=helper;
        const version=this.versions.get(slot)?.findLast(x=>x<=before) || 0;
        store.prior=slot!=null && opaque===this.opaque ? this.term('snapshot',store.ref,version,opaque) : 0;
      }
    }
    effect(f,n,state,fields,confidence) {
      const e=super.effect(f,n,state,fields,confidence);
      if (this.staticViews && f.kind==='external' && ['view','pure'].includes(f.decl?.stateMutability) &&
          e.kind==='external_call') return e;
      if (fields.storage) {
        const slot=fields.storage.root.declaration_id;
        if (!this.versions.has(slot)) this.versions.set(slot,[]);
        this.versions.get(slot).push(this.sequence);
      }
      else if (['external','low_level','library_delegatecall'].includes(f.kind) ||
               ['low_level_call','contract_creation','external_call'].includes(e.kind)) this.opaque=this.sequence;
      return e;
    }
    unknown(...args) { super.unknown(...args); this.opaque=++this.sequence; }
  };
}
module.exports={balanceSlot,snapshotReferences};
