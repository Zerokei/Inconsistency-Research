'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { walk, sha } = require('../../73-smt-path-feasibility/ast.cjs');
const { root, prepare } = require('../../75-authority-slot-writes/source.cjs');
const registryBytes = fs.readFileSync(path.join(root, 'datasets/manifest.json'));
const REGISTRY = '9a012e906e9da591751e50e343b026b2a0bb6b67e724cd10a3330d345cf46a31';
if (sha(registryBytes) !== REGISTRY) throw Error('Archive inventory changed');
const registry = JSON.parse(registryBytes);
const write = (name, value) => fs.writeFileSync(path.join(__dirname,name), JSON.stringify(value,null,2)+'\n');
const phase = /^(?:_*init(?:ialize|ialise)?(?:$|[A-Z_])|reinitializer$|initializer$|initialiser$)/;
const strip = s => s.replace(/\/\*[\s\S]*?\*\/|\/\/[^\n]*/g,'').trim();
const groups = new Map(), projects = new Set(), excluded = [];
for (const c of registry.cases.filter(c => c.directory.startsWith('datasets/test_cases/'))) {
  projects.add(c.project);
  for (const s of c.source_files) {
    if (s.source_flags.some(x => ['public-reproduction','reconstructed'].includes(x))) {
      excluded.push(s.path); continue;
    }
    const k = c.project + '|' + s.sha256;
    if (!groups.has(k)) groups.set(k,{project:c.project,sha:s.sha256,paths:[],dependency_only:s.target_scope?.dependency_only_sections||[]});
    groups.get(k).paths.push(s.path);
  }
}
const tasks = {}, index = [], failures = [], modes = {};
for (const unit of groups.values()) {
  let u;
  try {u = prepare(unit, process.env.AUTHORITY_AST_CACHE);} catch(e) {
    if (/assert|hash|ENOENT/i.test(e.name+' '+e.message)) throw e;
    failures.push({sha:unit.sha,reason:e.message}); continue;
  }
  modes[u.mode] = (modes[u.mode]||0)+1;
  const contracts = u.tree.nodes.filter(n=>n.nodeType==='ContractDefinition');
  const defs = contracts.flatMap(c=>c.nodes.filter(n=>['FunctionDefinition','ModifierDefinition'].includes(n.nodeType) && n.body).map(n=>({c,n})));
  const byId = new Map(defs.map(d=>[d.n.id,d]));
  function helpers(d) {
    const out = new Set();
    for (const x of walk(d.n)) {
      const e = x.nodeType==='ModifierInvocation'?x.modifierName:x.nodeType==='FunctionCall'?x.expression:null;
      if (!e) continue;
      if(byId.has(e.referencedDeclaration)) out.add(byId.get(e.referencedDeclaration));
      else if(e.nodeType==='Identifier'||x.nodeType==='ModifierInvocation') {
        const matches = defs.filter(a=>a.n.name===e.name && (a.c===d.c || d.c.baseContracts.some(b=>b.baseName.name===a.c.name||b.baseName.namePath===a.c.name)));
        if(matches.length===1) out.add(matches[0]);
      }
    }
    return [...out];
  }
  function closure(d) {
    const seen=new Set([d]), queue=[[d,0]];
    for(let i=0;i<queue.length;i++) {
      const [m,depth]=queue[i]; if(depth===4) continue;
      for(const h of helpers(m)) if(!seen.has(h)){ seen.add(h); queue.push([h,depth+1]); }
    }
    return [...seen];
  }
  function snippet(d) {
    return {contract:d.c.name,line:u.lineAt(d.n),source:strip(u.text(d.n))};
  }
  for(const d of defs) {
    const {c,n}=d;
    if(!['public','external'].includes(n.visibility)||n.kind==='constructor'||n.isConstructor||n.name===c.name||
      ['pure','view'].includes(n.stateMutability)||!n.name||c.contractKind==='library'||n.nodeType!=='FunctionDefinition') continue;
    if(unit.dependency_only.some(s=>u.lineAt(n)>=s.start_line&&u.lineAt(n)<=s.end_line)) continue;
    const body=strip(u.text(n.body));
    // Match a first-use state gate on a scalar written by this entry, including boolean sentinels.
    const slots=new Set(contracts.filter(a=>a===c||c.linearizedBaseContracts?.includes(a.id)).flatMap(a=>a.nodes.filter(x=>x.nodeType==='VariableDeclaration').map(x=>x.name)));
    const gate=[...body.matchAll(/(?:require|if|assert)\s*\(\s*(?:!\s*([\w$]+)\b|([\w$]+)\s*(?:==|!=)\s*(?:address\s*\(\s*0\s*\)|false\b|0\b))/g)]
      .map(m=>m[1]||m[2]).filter(s=>slots.has(s)&&new RegExp('\\b'+s+'\\s*=(?!=)').test(body));
    const named=phase.test(n.name)||n.modifiers.some(m=>phase.test(m.modifierName.name||m.modifierName.namePath||''));
    if(!named&&!gate.length) continue;
    const line=u.lineAt(n);
    const key=sha(JSON.stringify([unit.project,c.name,strip(u.text(n))]));
    const site={sha:u.sha,contract:c.name,fn:n.name,line,paths:unit.paths};
    const prior=index.find(row=>row.key===key);
    // Distinct source hashes may have different inheritance or constructors.
    const taskKey=sha(key+u.sha);
    const ctx=closure(d);
    const bases=contracts.filter(a=>a===c||c.linearizedBaseContracts?.includes(a.id));
    const constructors=defs.filter(a=>bases.includes(a.c)&&(a.n.kind==='constructor'||a.n.isConstructor||a.n.name===a.c.name));
    const creators=defs.filter(a=>a!==d && [...walk(a.n.body)].some(x=>x.nodeType==='NewExpression' && (x.typeName?.name||x.typeName?.namePath||x.typeName?.pathNode?.name)===c.name));
    tasks[taskKey]={entry:snippet(d),related:ctx.slice(1,25).map(snippet),truncated_helpers:Math.max(0,ctx.length-25),
      constructors:constructors.map(snippet),creation_sites:creators.map(snippet),state:bases.flatMap(a=>a.nodes.filter(x=>x.nodeType==='VariableDeclaration').map(x=>strip(u.text(x))))};
    if(prior) prior.instances.push({taskKey,...site}); else index.push({key,project:unit.project,instances:[{taskKey,...site}]});
  }
}
write('scope.json',{registry_version:registry.registry_version,registry_sha256:REGISTRY,projects:[...projects].sort(),units:[...groups.values()],excluded,failures,modes});
write('entries.json',index); write('inputs.json',tasks);
console.log({projects:projects.size,units:groups.size,failed:failures.length,entries:index.length,tasks:Object.keys(tasks).length});
