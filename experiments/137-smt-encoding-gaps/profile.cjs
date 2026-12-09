'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {createHash}=require('node:crypto');
const {execFileSync}=require('node:child_process');
const {gzipSync,gunzipSync}=require('node:zlib');
const {walk}=require('../73-smt-path-feasibility/ast.cjs');
const {parseSources}=require('../116-cross-contract-source-authorization/source-ast.cjs');
const {loadSources}=require('../116-cross-contract-source-authorization/build.cjs');
const {Encoding}=require('../135-always-passing-auth/proof.cjs');
const {detect}=require('../135-always-passing-auth/detector.cjs');
const {explain}=require('./classify.cjs');
const {Pilot,configurations}=require('./pilot.cjs');
const manifest=require('./manifest.json');
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
function pinned(relative,expected){
  const bytes=fs.readFileSync(path.join(__dirname,relative));
  assert.equal(sha(bytes),expected,relative);return bytes;
}
const {projects}=JSON.parse(pinned(manifest.inventory,manifest.inventory_sha256));
const baseline=JSON.parse(pinned(manifest.baseline,manifest.baseline_sha256));
for(const file of ['detector.cjs','proof.cjs']) pinned('../135-always-passing-auth/'+file,baseline.files[file]);
const frozen=JSON.parse(gunzipSync(pinned('../135-always-passing-auth/candidates.json.gz',baseline.files['candidates.json.gz'])));
const registry=gunzipSync(fs.readFileSync(path.resolve(__dirname,manifest.registry_snapshot)));
assert.equal(sha(registry),manifest.registry_sha256);

function observe(views) {
  const first = new WeakSet(), active=new WeakMap(), guards=[];
  const original=Encoding.prototype.term;
  // detect constructs a fresh Encoding per explicit check. Only its first top-level
  // term is the guard; later calls on it translate the path prefix and are ignored.
  Encoding.prototype.term=function(node,expected){
    const fresh=!first.has(this);
    if(fresh){ first.add(this);active.set(this,[]);assert.equal(expected,'Bool'); }
    const stack=active.get(this);
    if(!stack) return original.call(this,node,expected);
    const failed=[];
    stack.push(failed);
    const term=original.call(this,node,expected);
    stack.pop();
    if(!term && !failed.length) failed.push(explain(node,expected,this));
    if(stack.length && !term) stack[stack.length-1].push(...failed);
    if(fresh){
      active.delete(this);
      guards.push({node,decl:this.decl,encoded:!!term,failed});
    }
    return term;
  };
  let counts;
  try { counts=detect(views).counts; } finally { Encoding.prototype.term=original; }
  return {counts,guards};
}
function profile(project){
  const {views,unresolved}=parseSources(loadSources(project));
  assert.equal(unresolved.length,0);
  const owners=new WeakMap();
  for(const view of views) for(const contract of view.tree.nodes.filter(n=>n.nodeType==='ContractDefinition'))
    for(const fn of contract.nodes.filter(n=>n.body)) for(const node of walk(fn.body)){
      if(node.nodeType==='IfStatement') owners.set(node.condition,{view,contract,fn,kind:'ifRevert'});
      if(node.nodeType==='FunctionCall' && node.expression.name==='require' && node.arguments.length)
        owners.set(node.arguments[0],{view,contract,fn,kind:'require'});
    }
  const {counts,guards}=observe(views);
  const original=frozen.find(r=>r.project===project.project_id);
  assert.deepEqual(counts,original.counts,project.project_id);
  const rows=[], kinds={require:0,ifRevert:0}, occurrence=new Map(), definitions=[];
  for(const {node,decl,encoded,failed} of guards){
    const {view,contract,fn,kind}=owners.get(node);
    kinds[kind]++;
    if(encoded) continue;
    assert(failed.length>0);
    const loc=view.location(node), text=view.text.slice(loc.start,loc.end);
    const id=view.path+'@'+node.src, ordinal=occurrence.get(id)||0;
    occurrence.set(id,ordinal+1);
    const pilot=[];
    for(const [name,features] of Object.entries(configurations)){
      const encoder=new Pilot(decl,new Set(features));
      const term=encoder.term(node,'Bool');
      if(!term) continue;
      pilot.push(name);
      if(name==='all_four') definitions.push(['(reset)','(set-logic QF_BV)',encoder.declarations(),
        '(define-fun guard () Bool '+term+')'].join('\n'));
    }
    rows.push({project:project.project_id,file:view.path,src:node.src,ordinal,line:loc.startLine,
      contract:contract.name,fn:fn.name,kind,mode:view.mode,expression:text,
      primary:failed[0][0],frontier:[...new Map(failed.map(pair=>[JSON.stringify(pair),pair])).values()],pilot});
  }
  assert.deepEqual(kinds,{require:counts.require,ifRevert:counts.ifRevert});
  assert.equal(rows.length,counts.unsupported);
  if(definitions.length){
    const response=execFileSync('z3',['-in'],{input:definitions.join('\n')+'\n',encoding:'utf8'});
    assert.equal(response.trim(),'','Invalid SMT definitions for '+project.project_id);
  }
  return rows;
}
if(require.main===module){
  if(process.argv[2]==='--batch'){
    const i=Number(process.argv[3]);
    process.stdout.write(JSON.stringify(projects.slice(i,i+4).flatMap(profile)));
  } else if(process.argv[2]==='--out' && process.argv[3]){
    const rows=[];
    for(let i=0;i<projects.length;i+=4){
      const bytes=execFileSync(process.execPath,[__filename,'--batch',String(i)],{maxBuffer:64*1024*1024});
      rows.push(...JSON.parse(bytes));
    }
    assert.equal(rows.length,3930);
    assert.equal(new Set(rows.map(r=>[r.project,r.file,r.src,r.ordinal].join('|'))).size,rows.length);
    fs.writeFileSync(process.argv[3],gzipSync(JSON.stringify(rows)),{flag:'wx'});
    console.log('Reconciled',projects.length,'bundles;',rows.length,'unencoded checks');
  } else throw Error('Use --out <new gzip file> or --batch <start>');
}
