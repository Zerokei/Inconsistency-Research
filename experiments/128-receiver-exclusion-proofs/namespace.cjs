'use strict';
const {walk}=require('../73-smt-path-feasibility/ast.cjs');
const {sender,builtin,type,evidence}=require('./authority.cjs');

// Certify effects on two related ledgers: a per-namespace aggregate record
// and per-account records of the same numeric type. The proof concerns the
// upstream caller's partition. It does not infer authorization from a single
// caller-keyed mapping (for example, a self-registration flag).
function namespaceProof(ctx) {
  if (Number(ctx.version.split('.')[1])<8) return;
  const roots=new Map();
  function numericRecord(t,seen=new Set()) {
    if (!t||seen.has(t)) return false;
    if (t.nodeType==='ElementaryTypeName') return /^uint\d*$/.test(t.name);
    if (t.nodeType==='ArrayTypeName') return !!t.length && numericRecord(t.baseType,seen);
    const def=ctx.byId.get(t.referencedDeclaration);
    return def?.nodeType==='StructDefinition' && def.members.every(m=>numericRecord(m.typeName,new Set([...seen,t])));
  }
  for(const field of ctx.members.filter(n=>n.stateVariable)) {
    let depth=0,t=field.typeName;
    while(t?.nodeType==='Mapping' && t.keyType.name==='address') {depth++;t=t.valueType;}
    if ((depth===1||depth===2) && t?.nodeType==='UserDefinedTypeName' && numericRecord(t))
      roots.set(field.id,{field,depth,record:t.referencedDeclaration});
  }
  if (![...roots.values()].some(a=>a.depth===1&&[...roots.values()].some(b=>b.depth===2&&b.record===a.record))) return;
  const stop=Symbol('unknown');
  const bail=()=>{throw stop;};
  const notes=new Map(), written=new Set(), visited=new Set();
  const CALLER='caller';
  function mark(kind,n,field) {
    const site={kind,...evidence(ctx,n),...(field&&{field:field.name})};
    notes.set(JSON.stringify(site),site);
  }
  function inspect(fn,parameters,depth=0) {
    if (!fn?.body || fn.modifiers.length || fn.returnParameters.parameters.some(p=>p.storageLocation==='storage') || depth>20) bail();
    const key=fn.id+':'+parameters.map(p=>p||'-').join(',');
    if (visited.has(key)) return;
    visited.add(key);
    if (visited.size>256) bail();
    const env=new Map(fn.parameters.parameters.map((p,i)=>[p.id,parameters[i]]));
    const locals=new Map(), unstable=new Set();
    const nodes=[...walk(fn.body)];
    function noteAssignment(e) {
      if (!e) return;
      if (e.nodeType==='Identifier') unstable.add(e.referencedDeclaration);
      if (e.nodeType==='TupleExpression') e.components.forEach(noteAssignment);
    }
    for (const n of nodes) {
      if(n.nodeType==='VariableDeclarationStatement'&&n.declarations.length===1&&n.declarations[0])
        locals.set(n.declarations[0].id,n.initialValue);
      if(n.nodeType==='Assignment') noteAssignment(n.leftHandSide);
      if(n.nodeType==='UnaryOperation' && ['++','--','delete'].includes(n.operator)) noteAssignment(n.subExpression);
    }
    function origin(n,seen=new Set()) {
      if (!n || seen.has(n)) return;
      if (sender(n)) return CALLER;
      if (n.nodeType==='Identifier') {
        const id=n.referencedDeclaration;
        if (unstable.has(id)) return;
        if (env.has(id)) return env.get(id);
        const decl=ctx.byId.get(id);
        if (!decl?.stateVariable && (decl?.storageLocation==='storage'||type(decl)==='address'))
          return origin(locals.get(id),new Set([...seen,n]));
      }
      if (n.nodeType==='IndexAccess') {
        const base=n.baseExpression;
        if (base.nodeType==='Identifier' && roots.has(base.referencedDeclaration) && origin(n.indexExpression)===CALLER)
          return base.referencedDeclaration;
        return origin(base,seen);
      }
      if (n.nodeType==='MemberAccess') return origin(n.expression,seen);
    }
    function verifyWrite(n,site) {
      if (!n) return;
      if (n.nodeType==='TupleExpression') {n.components.forEach(e=>verifyWrite(e,site));return;}
      let head=n;
      while (['IndexAccess','MemberAccess'].includes(head.nodeType)) head=head.baseExpression||head.expression;
      if (head.nodeType!=='Identifier') bail();
      const decl=ctx.byId.get(head.referencedDeclaration);
      if (decl?.nodeType!=='VariableDeclaration') bail();
      if (!decl.stateVariable && decl.storageLocation!=='storage') return;
      // Rebinding a storage local invalidates a previous alias proof.
      if (head===n && !decl.stateVariable) bail();
      const field=roots.get(origin(n));
      if (!field) bail();
      written.add(field);mark('partitioned_write',site,field.field);
    }
    for (const n of nodes) {
      if(n.nodeType==='InlineAssembly'||n.nodeType==='NewExpression'||n.nodeType==='FunctionCallOptions'||n.function) bail();
      if(n.nodeType==='Assignment') verifyWrite(n.leftHandSide,n);
      if(n.nodeType==='UnaryOperation' && ['++','--','delete'].includes(n.operator)) verifyWrite(n.subExpression,n);
      if(n.nodeType==='VariableDeclarationStatement' && n.declarations.length===1 && n.declarations[0]?.storageLocation==='storage') {
        const field=roots.get(origin(n.initialValue));
        if (!field) bail();
        mark('partitioned_reference',n,field.field);
      }
      if(n.nodeType!=='FunctionCall' || ['typeConversion','structConstructorCall'].includes(n.kind)) continue;
      const head=n.expression,target=ctx.byId.get(head.referencedDeclaration);
      if(['EventDefinition','ErrorDefinition'].includes(target?.nodeType)) continue;
      if(['require','assert','revert','type'].some(name=>builtin(head,name))) continue;
      let sub=ctx.dispatch(head), actuals=n.arguments;
      const owner=ctx.owner.get(target);
      if(owner?.contractKind==='library' && ['internal','private'].includes(target.visibility)) {
        if (head.nodeType==='Identifier' || head.nodeType==='MemberAccess' && head.expression.referencedDeclaration===owner.id) sub=target;
        else if (head.nodeType==='MemberAccess' && /(?:bound|attached)_to/.test(head.typeDescriptions?.typeIdentifier)) {
          sub=target;
          actuals=[head.expression,...n.arguments];
        }
      }
      if(!sub||n.names?.length||sub.parameters.parameters.length!==actuals.length) bail();
      const args=actuals.map(a=>origin(a));
      if (sub.parameters.parameters.some((p,i)=>p.storageLocation==='storage' && !roots.has(args[i]))) bail();
      // Solc rejects persistent writes in view/pure functions. Still inspect
      // their bodies for external calls, assembly, and storage-reference escapes.
      inspect(sub,args,depth+1);
    }
  }
  if (ctx.fn.stateMutability==='payable'||ctx.fn.returnParameters.parameters.length) return;
  try {inspect(ctx.fn,[]);} catch(error) {if(error===stop) return;throw error;}
  const touched=[...written];
  if (touched.length!==2||touched[0].record!==touched[1].record||touched[0].depth===touched[1].depth) return;
  for(const {field} of touched) mark('ledger_declaration',field);
  return {kind:'caller_partitioned_accounts',entry:evidence(ctx,ctx.fn),evidence:[...notes.values()]};
}
module.exports={namespaceProof};
