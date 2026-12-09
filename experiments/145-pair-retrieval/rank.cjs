'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const zlib = require('node:zlib');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {walk, callable} = require('../73-smt-path-feasibility/ast.cjs');
const cfg = require('./manifest.json');
const hash = s => crypto.createHash('sha256').update(s).digest('hex');
const set = xs => new Set(xs);
const intersect = (a,b) => [...a].filter(v => b.has(v));
const jac = (a,b) => intersect(a,b).length / (new Set([...a,...b]).size || 1);
const dice = (a,b) => 2*intersect(a,b).length / (a.size+b.size || 1);
const norm = s => (s || '').replace(/^_+|_+$/g,'').toLowerCase();
const tokens = s => (s || '').replace(/([a-z0-9])([A-Z])/g,'$1 $2').toLowerCase().match(/[a-z]+/g) || [];
const params = n => n?.parameters?.parameters || [];
const name = n => n?.name || n?.namePath || n?.pathNode?.name || '';
const families = [['deposit','withdraw'],['mint','burn'],['increase','decrease'],['add','remove'],['buy','sell'],['lock','unlock'],['set','get'],['create','update','cancel'],['preview','execute']];
const actorWord = /sender|caller|owner|user|holder|payer|receiver|recipient|operator|spender|account|borrower|lender|delegate|beneficiary|strategy|router|vault|from|^to$/i;
const objects = /id$|index$|token|asset|pool|vault|market|order|position|strategy|share|account/i;
const methods = new Set(['FunctionDefinition','ModifierDefinition']);
const facts = ['reads','writes','helpers','external','names','actors','ids','forks','objectKeys','mutObjects','boundActors'];
const blank = () => Object.fromEntries(facts.map(k=>[k,new Set()]));
const literal = (view,n) => {const loc=view.location(n);return view.text.slice(loc.start,loc.end);};
function makeIndex(views) {
  const contracts = [], byName = new Map(), byLocation = new Map();
  for (const v of views) for (const n of v.tree.nodes.filter(n=>n.nodeType==='ContractDefinition')) {
    const c = {v,n,methods:[],fields:new Map()};
    contracts.push(c);
    if (!byName.has(n.name)) byName.set(n.name,[]);
    byName.get(n.name).push(c);
    for (const m of n.nodes) {
      if (m.nodeType==='VariableDeclaration') c.fields.set(m.name,m);
      if (!methods.has(m.nodeType) || !m.body) continue;
      const record={c,n:m,signature:m.name+'('+params(m).map(p=>literal(v,p.typeName).replace(/\s+/g,'')).join(',')+')'};
      c.methods.push(record);
      const loc=v.location(m);
      byLocation.set(loc.path+':'+loc.start,record);
    }
  }
  function lineage(c,seen=new Set()) {
    if (!c || seen.has(c)) return [];
    seen.add(c);
    const parents=(c.n.baseContracts||[]).map(b=>name(b.baseName).split('.').at(-1)).reverse();
    return [c,...parents.flatMap(p=>{
      const hits=byName.get(p)||[];
      return lineage(hits.find(x=>x.v===c.v) || (hits.length===1 && hits[0]),seen);
    })];
  }
  const hasChild=set(contracts.flatMap(c=>lineage(c).slice(1)));
  const roots=contracts.filter(c=>c.n.contractKind==='contract' && !c.n.abstract && !hasChild.has(c) && c.v.production(c.n)
     && !/(?:^|\W)(mock|test|harness)(?:[A-Z_]|$)/i.test(c.n.name));
  return {lineage, roots, byLocation};
}
function profiles(views) {
  const index=makeIndex(views);
  const list=[];
  for (const runtime of index.roots) {
    const chain=index.lineage(runtime), all=chain.flatMap(c=>c.methods);
    const visible=new Map(), fields=new Map();
    for (const c of chain) for (const [s,decl] of c.fields) if (!fields.has(s) && !decl.constant) fields.set(s,c.n.name+'.'+s);
    for (const m of all) if (m.n.nodeType==='FunctionDefinition' && ['external','public'].includes(m.n.visibility)
      && !['constructor','receive','fallback'].includes(m.n.kind) && !m.n.isConstructor && m.n.name && m.n.name!==m.c.n.name
      && !visible.has(m.signature)) visible.set(m.signature,m);
    for (const entry of visible.values()) {
      if (!entry.c.v.production(entry.n) || ['view','pure'].includes(entry.n.stateMutability)) continue;
      const f=blank(), snippets=new Map(), seen=new Set(), receiver=runtime.n.name;
      const ident=receiver+'/'+entry.signature;
      tokens(entry.n.name).forEach(x=>f.names.add(x));
      const admitted=(m,role) => {
        const loc=m.c.v.location(m.n);
        const key=loc.path+':'+loc.startLine;
        if (!snippets.has(key)) snippets.set(key,{file:loc.path,line:loc.startLine,end:loc.endLine,role,contract:m.c.n.name,signature:m.signature});
      };
      function visit(m,env,depth,stack) {
        if (depth>4 || stack.has(m)) return;
        const context=m.c.v.location(m.n).path+':'+m.n.src+':'+JSON.stringify([...env]);
        if (seen.has(context)) return;
        seen.add(context); admitted(m,depth?'helper':'entry');
        const v=m.c.v, locals=new Map(env), localFields=new Map();
        const refRecord=head=>{
          const loc=v.references.get(head?.referencedDeclaration);
          return loc && index.byLocation.get(loc.path+':'+loc.start);
        };
        function target(head,argc,isMod=false) {
          const methodName=name(head)||head?.memberName;
          const ref=refRecord(head);
          const superCall=head?.expression?.name==='super';
          if (head?.nodeType==='MemberAccess' && !superCall && head.expression?.name!=='this') return ref;
          if (ref && (superCall || ref.n.visibility==='private' || (!ref.n.virtual && !ref.n.overrides))) return ref;
          const options=(superCall?index.lineage(m.c).slice(1).flatMap(x=>x.methods):all)
            .filter(x=>x.n.name===methodName && params(x.n).length===argc && (x.n.nodeType==='ModifierDefinition')===isMod);
          if (ref) return options.find(x=>x.signature===ref.signature)||ref;
          if (new Set(options.map(x=>x.signature)).size===1) return options[0];
        }
        function origin(n) {
          if (!n) return '';
          if (n.nodeType==='Identifier') return locals.get(n.name) || norm(n.name);
          if (n.nodeType==='MemberAccess') return origin(n.expression)+'.'+norm(n.memberName);
          if (n.nodeType==='IndexAccess') return origin(n.baseExpression)+'['+origin(n.indexExpression)+']';
          if (n.nodeType==='FunctionCall') return norm(name(callable(n))||callable(n).memberName)+'('+n.arguments.map(origin).join(',')+')';
          return n.nodeType==='Literal'?String(n.value):'';
        }
        function storage(n) {
          if (!n) return null;
          if (n.nodeType==='Identifier') {
            if (localFields.has(n.name)) return localFields.get(n.name);
            if (!locals.has(n.name) && fields.has(n.name)) return {base:fields.get(n.name),keys:[],members:[]};
          }
          if (n.nodeType==='MemberAccess' || n.nodeType==='IndexAccess') {
            const indexed=n.nodeType==='IndexAccess',root=storage(indexed?n.baseExpression:n.expression);
            if (root) return indexed?{...root,keys:[...root.keys,origin(n.indexExpression)]}:{...root,members:[...root.members,n.memberName]};
          }
          return null;
        }
        function access(n,write) {
          const s=storage(n);
          if (!s) return;
          f.reads.add(s.base);
          const obj=receiver+':'+s.base;
          for (const key of s.keys.filter(Boolean)) {
            f.objectKeys.add(obj+'['+key+']');
            if (actorWord.test(key)) f.boundActors.add(obj+'['+key+']');
          }
          if (write) {
            f.writes.add(s.base);
            f.mutObjects.add(obj+(s.keys.length?'[]':''));
          }
        }
        function call(next,args) {
          if (!next) return;
          const h=next.c.n.name+'.'+next.signature;
          f.helpers.add(h);
          const values=params(next.n).map((p,i)=>[p.name,origin(args[i])||norm(p.name)]);
          visit(next,new Map(values),depth+1,new Set([...stack,m]));
        }
        for (const mod of m.n.modifiers||[]) call(target(mod.modifierName,(mod.arguments||[]).length,true),mod.arguments||[]);
        for (const n of walk(m.n.body)) {
          if (n.nodeType==='VariableDeclarationStatement' && n.declarations.length===1 && n.declarations[0]) {
            const d=n.declarations[0];
            if (d.storageLocation==='storage') {const s=storage(n.initialValue);if (s) localFields.set(d.name,s);}
            if (n.initialValue) locals.set(d.name,origin(n.initialValue)||norm(d.name));
          }
          if (['MemberAccess','IndexAccess','Identifier'].includes(n.nodeType)) access(n,false);
          if (n.nodeType==='Assignment') access(n.leftHandSide,true);
          if (n.nodeType==='UnaryOperation' && ['delete','++','--'].includes(n.operator)) access(n.subExpression,true);
          if (n.nodeType==='IfStatement') {
            const successors=[...walk(n)].filter(z=>z.nodeType==='FunctionCall').map(z=>name(callable(z))||callable(z).memberName).filter(Boolean);
            if (successors.length>1) successors.forEach(s=>f.forks.add(m.c.n.name+'.'+m.signature+'>'+s));
          }
          if (n.nodeType==='MemberAccess' && n.expression?.name==='msg' && n.memberName==='sender') f.actors.add('msg.sender');
          if (n.nodeType!=='FunctionCall') continue;
          const head=callable(n), args=n.arguments;
          if (head.nodeType==='MemberAccess') {
            if (['push','pop'].includes(head.memberName)) access(head.expression,true);
            else if (!['super','this'].includes(head.expression?.name)) f.external.add(head.memberName);
          }
          const next=target(head,args.length);
          if (next && (head.nodeType!=='MemberAccess' || ['super','this'].includes(head.expression?.name) || next.c.n.contractKind==='library')) call(next,args);
          for (const a of args) if (['Identifier','MemberAccess'].includes(a.nodeType) && actorWord.test(origin(a))) f.actors.add(origin(a));
        }
      }
      const env=new Map(params(entry.n).map(p=>[p.name,norm(p.name)]));
      params(entry.n).forEach(p=>{if (objects.test(p.name)) f.ids.add(norm(p.name));if (actorWord.test(p.name)) f.actors.add(norm(p.name));});
      visit(entry,env,0,new Set());
      const w=[...snippets.values()];
      list.push({id:ident,f,snippets:w,decl:w[0].file+':'+w[0].line});
    }
  }
  if (new Set(list.map(x=>x.id)).size!==list.length) throw Error('ambiguous entry identity');
  return list.sort((a,b)=>a.id.localeCompare(b.id));
}
function score(a,b) {
  const x=a.f,y=b.f;
  const names=jac(x.names,y.names);
  const kin=families.some(g=>g.some(s=>x.names.has(s)) && g.some(s=>y.names.has(s)));
  const storage=(dice(x.reads,y.reads)+dice(x.writes,y.writes))/2;
  const calls=jac(set([...x.helpers,...x.external]),set([...y.helpers,...y.external]));
  const base=storage+calls+Math.max(names,kin?0.4:0)+jac(x.actors,y.actors)+jac(x.ids,y.ids)+jac(x.forks,y.forks);
  // Object identity includes the receiver, storage declaration and recovered key provenance.
  const extra=dice(x.objectKeys,y.objectKeys)+dice(x.mutObjects,y.mutObjects)+dice(x.boundActors,y.boundActors);
  return [base,base+extra].map(v=>Math.round(v*1e6));
}
function run(spec) {
  const inputs=loadSources(spec).map((v,i)=>({...v,unit:v.path.split('/buggy/')[1],path:'u'+(i+1)}));
  const {views,unresolved}=parseSources(inputs);
  if (unresolved.length || views.length!==inputs.length) throw Error(JSON.stringify(unresolved));
  const entries=profiles(views), rows=[];
  for (let i=0;i<entries.length;i++) for (let j=i+1;j<entries.length;j++) {
    const a=entries[i],b=entries[j];
    if (a.decl===b.decl) continue;
    const key=hash(a.id+'\n'+b.id);
    rows.push({pair:[a.id,b.id],score:score(a,b),key});
  }
  const ranks=[0,1].map(k=>[...rows].sort((a,b)=>b.score[k]-a.score[k]||a.key.localeCompare(b.key)));
  const selected=new Map();
  for (const arm of ranks) for (const row of arm.slice(0,cfg.K)) selected.set(row.key,row);
  const selectedRows=[...selected.values()].sort((a,b)=>a.key.localeCompare(b.key));
  const relevant=set(selectedRows.flatMap(r=>r.pair));
  const refs=new Map();
  for (const e of entries.filter(e=>relevant.has(e.id))) for (const item of e.snippets) {
    const key=item.file+':'+item.line;
    if (!refs.has(key)) refs.set(key,item);
  }
  const packet={pairs:selectedRows.map(r=>({id:r.key.slice(0,14),functions:r.pair})),
    entries:entries.filter(e=>relevant.has(e.id)).map(e=>({id:e.id,source:e.snippets.map(s=>s.file+':'+s.line)})),
    source:[...refs.values()].map(s=>({id:s.file+':'+s.line,contract:s.contract,code:inputs.find(x=>x.path===s.file).text.split('\n').slice(s.line-1,s.end).join('\n')}))};
  return {modes:views.map(v=>[v.path,v.mode]),entries:entries.map(e=>({id:e.id,decl:e.decl})),rankings:ranks.map(rr=>rr.map(r=>[r.key.slice(0,14),...r.pair])),packet};
}
const out=process.argv[2];
if (!out) throw Error('pass a new output directory');
fs.mkdirSync(out,{recursive:true});
for (const project of cfg.projects) {
  const r=run(project);
  fs.writeFileSync(path.join(out,project.id+'.json.gz'),zlib.gzipSync(JSON.stringify(r)),{flag:'wx'});
  console.log(project.id,r.entries.length,r.rankings[0].length,r.packet.pairs.length);
}
