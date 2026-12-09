'use strict';
const fs = require('node:fs'), path = require('node:path'), assert = require('node:assert/strict');
const {scope,prepare} = require('../75-authority-slot-writes/source.cjs');
const {sha,walk,span,callable} = require('../73-smt-path-feasibility/ast.cjs');
const local = require('../77-external-contract-identity/results.json');
const expanded = require('../77-external-contract-identity/v2/results.json');
const smoke = Object.values(require('../78-decider-path-smoke/requests.json'));
const {model,questions}=smoke[0];
assert(smoke.every(p=>p.model===model && JSON.stringify(p.questions)===JSON.stringify(questions)));
const corpus=scope(), observations=new Map(), packets={}, items=[];
const bytes=x=>JSON.stringify(x,null,2)+'\n';
const canonical=x=>JSON.stringify(x);
function observe(id,project,name,line,source,lines,proof){
  const key=canonical([id,source,line,lines]);
  if(!observations.has(key))observations.set(key,{id,project,name,line,source,lines,proofs:[]});
  observations.get(key).proofs.push(proof);
}
for(const e of local.entries.filter(x=>x.links.length))
  for(const c of e.calls.filter(c=>!c.gated))for(const edge of c.evidence)
    observe(e.id,e.project,e.name,e.line,e.sha,[c.line,edge.line],{kind:'local',member:c.member,link:edge.link});
for(const e of expanded.evidence)for(const c of e.copies)for(const t of c.traces)
  observe(e.id,e.project,e.entry,c.line,c.sha,t.map(s=>s[1]),{kind:'expanded',trace:t});
const {pinned_typed,typed}=expanded.modes;
assert.equal(pinned_typed+typed,109);
const grouped=Map.groupBy ? Map.groupBy([...observations.values()],o=>o.source) : new Map();
if(!grouped.size)for(const o of observations.values()){if(!grouped.has(o.source))grouped.set(o.source,[]);grouped.get(o.source).push(o);}
for(const [digest,obs] of grouped){
  const unit=corpus.units.find(u=>u.sha===digest), src=prepare(unit,process.env.AUTHORITY_AST_CACHE);
  const fns=[...walk(src.tree)].filter(n=>n.body&&['FunctionDefinition','ModifierDefinition'].includes(n.nodeType));
  const byId=new Map(fns.map(n=>[n.id,n]));
  const ranges=fns.map(n=>[src.lineAt(n),src.lineAt({src:(span(n)[1]-1)+':0:0'}),n]);
  const enclosing=l=>{const range=ranges.find(([a,b])=>a<=l&&l<=b); assert(range, digest+' '+l);return range[2];};
  function rendered(n){
    const clean=src.text(n).replace(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\/\/[^\n]*|\/\*[\s\S]*?\*\//g,m=>m.startsWith('/')?m.replace(/[^\n]/g,' '):m);
    return clean.split('\n').map((v,i)=>v.trim()?(src.lineAt(n)+i)+' '+v.trim():'').filter(Boolean).join('\n');
  }
  for(const o of obs){
    const core=[...new Set([o.line,...o.lines].map(enclosing))], selected=new Set(core);
    // Deterministic one-hop closure: definitions for entry/path modifiers and internal calls on observed lines.
    for(const n of core){
      for(const mod of n.modifiers||[]){const impl=byId.get(mod.modifierName.referencedDeclaration);if(impl)selected.add(impl);}
      for(const c of walk(n.body)){
        if(c.nodeType!=='FunctionCall'||!o.lines.includes(src.lineAt(c)))continue;
        const e=callable(c);
        if(!e.typeDescriptions?.typeIdentifier?.startsWith('t_function_internal'))continue;
        const impl=byId.get(e.referencedDeclaration);if(impl)selected.add(impl);
      }
    }
    const payload={model,state:{entry:o.name,source_lines:[...selected].map(rendered),observation:o.lines},questions};
    const key=sha(bytes(payload));
    packets[key]=payload;
    items.push({...o,request:key,functions:[...selected].map(n=>src.lineAt(n))});
  }
}
function freeze(file,obj){const target=path.join(__dirname,file),raw=bytes(obj);
 if(fs.existsSync(target))assert.equal(sha(fs.readFileSync(target)),sha(raw),file);else fs.writeFileSync(target,raw,{flag:'wx'});return sha(raw);}
const count=Object.keys(packets).length,entries=new Set(items.map(i=>i.id)).size;assert.equal(entries,126);
const manifest={experiment:79,model,endpoint:'https://openrouter.ai/api/alpha/decisions',
 registry_version:corpus.registry_version,registry_sha256:corpus.registry_sha256,
 scope:'../71-forwarding-census/v4/scope.json',scope_sha256:sha(fs.readFileSync(path.join(__dirname,'../71-forwarding-census/v4/scope.json'))),
 selection:'All focused local edges and expanded traces frozen in experiment 77/v2. Identical outbound packets deduplicated.',
 evidence:'Enclosing implementations for entry and all trace lines, their statically bound modifiers and one hop of bound internal calls on observed lines. No oracle-specific supplementation.',
 detector_sha256:['../77-external-contract-identity/results.json','../77-external-contract-identity/v2/results.json'].map(f=>sha(fs.readFileSync(path.join(__dirname,f)))),
 questions_sha256:sha(bytes(questions)),requests_sha256:freeze('requests.json',packets),entries,observations:items.length,
 budget:{unique_requests:count,concurrency:1,questions_per_request:1,semantic_retries:0},items};
freeze('manifest.json',manifest);
console.log({entries,observations:items.length,unique_requests:count,bytes:Buffer.byteLength(bytes(packets)),projects:new Set(items.map(i=>i.project)).size});
