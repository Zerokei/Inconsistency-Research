'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {execFileSync} = require('node:child_process');
const {gzipSync,gunzipSync} = require('node:zlib');
const {walk} = require('../73-smt-path-feasibility/ast.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {explain} = require('../137-smt-encoding-gaps/classify.cjs');
const {Encoding} = require('../138-always-passing-auth-v2/proof.cjs');
const {detect} = require('../138-always-passing-auth-v2/detector.cjs');
const cfg = require('./manifest.json');

const sha = bytes => createHash('sha256').update(bytes).digest('hex');
function pinned(file, digest) {
  const bytes = fs.readFileSync(path.resolve(__dirname,file));
  assert.equal(sha(bytes),digest,file);
  return bytes;
}
const {projects} = JSON.parse(pinned(cfg.inventory,cfg.inventory_sha256));
const lock = JSON.parse(pinned(cfg.baseline,cfg.baseline_sha256));
const baselineDir = path.dirname(cfg.baseline);
for (const file of ['detector.cjs','proof.cjs','../137-smt-encoding-gaps/classify.cjs'])
  pinned(path.join(baselineDir,file),lock.files[file]);
const frozen = JSON.parse(gunzipSync(pinned(path.join(baselineDir,'candidates.json.gz'),lock.files['candidates.json.gz'])));
assert.equal(sha(gunzipSync(fs.readFileSync(path.resolve(__dirname,cfg.registry_snapshot)))),cfg.registry_sha256);

function inspect(project) {
  const {views,unresolved} = parseSources(loadSources(project));
  assert.deepEqual(unresolved,[]);
  const owners = new WeakMap();
  for (const view of views) {
    for (const contract of view.tree.nodes.filter(n=>n.nodeType==='ContractDefinition')) {
      for (const fn of contract.nodes.filter(n=>n.body)) {
        for (const n of walk(fn.body)) {
          const context = {view,contract:contract.name,fn:fn.name};
          if (n.nodeType==='IfStatement') owners.set(n.condition,{...context,kind:'ifRevert'});
          if (n.nodeType==='FunctionCall' && n.expression?.name==='require' && n.arguments.length)
            owners.set(n.arguments[0],{...context,kind:'require'});
        }
      }
    }
  }
  const complete = new WeakSet(), stack = [], rows = [], occurrences = new Map();
  const original = Encoding.prototype.term;
  const kinds = {ifRevert:0,require:0};
  Encoding.prototype.term = function(node,expected) {
    if (complete.has(this)) return original.call(this,node,expected);
    const root = !stack.length;
    const failures = [];
    stack.push(failures);
    const value = original.call(this,node,expected);
    stack.pop();
    if (!value && !failures.length) failures.push({node,reason:explain(node,expected,this)});
    if (!root) {
      if (!value) stack.at(-1).push(...failures);
      return value;
    }
    complete.add(this); // Subsequent calls translate definedness or a path prefix.
    const {view,contract,fn,kind} = owners.get(node);
    kinds[kind]++;
    if (!value) {
      const source = n => { const l=view.location(n); return view.text.slice(l.start,l.end); };
      const key = view.path+'@'+node.src, ordinal = occurrences.get(key) || 0;
      occurrences.set(key,ordinal+1);
      rows.push({project:project.project_id,path:view.path,line:view.location(node).startLine,src:node.src,
        ordinal,contract,fn,kind,mode:view.mode,condition:source(node),primary:failures[0].reason[0],
        failed:failures.map(f=>({family:f.reason[0],tag:f.reason[1],expression:source(f.node)}))});
    }
    return value;
  };
  let counts;
  try { counts = detect(views).counts; } finally { Encoding.prototype.term = original; }
  assert.deepEqual(counts,frozen.find(b=>b.project===project.project_id).counts,project.project_id);
  assert.equal(rows.length,counts.unsupported);
  assert.deepEqual(kinds,{require:counts.require,ifRevert:counts.ifRevert});
  return rows;
}
if (process.argv[2]==='--batch') {
  const start=Number(process.argv[3]);
  process.stdout.write(JSON.stringify(projects.slice(start,start+4).flatMap(inspect)));
} else if (process.argv[2]==='--out') {
  const rows=[];
  for (let start=0; start<projects.length; start+=4) {
    const result=execFileSync(process.execPath,[__filename,'--batch',String(start)],{maxBuffer:64*1024*1024});
    rows.push(...JSON.parse(result));
  }
  assert.equal(rows.length,2897);
  assert.equal(new Set(rows.map(r=>[r.project,r.path,r.src,r.ordinal].join('|'))).size,rows.length);
  fs.writeFileSync(process.argv[3],gzipSync(JSON.stringify(rows)),{flag:'wx'});
  console.log('Reconciled',projects.length,'bundles and',rows.length,'unencoded checks');
} else throw Error('Expected --out <new file>');
