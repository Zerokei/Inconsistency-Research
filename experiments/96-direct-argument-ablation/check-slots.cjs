// Offline solc AST check of the annotated call, argument index and declaration.
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const assert = require('node:assert/strict');
const here = __dirname;
const root = path.resolve(here, '../..');
const read = p => fs.readFileSync(path.join(here,p));
const tasks = JSON.parse(read('tasks.json'));
const deps = JSON.parse(zlib.gunzipSync(read('compiler-deps.json.gz')));
const manifest = JSON.parse(read('manifest.json'));
const all = Object.entries(manifest.hashes);
function walk(node, f) {
  if (!node || typeof node !== 'object') return;
  f(node);
  for (const v of Object.values(node)) walk(v,f);
}
let total = 0;
const compiled = new Map();
for (const [id,t] of Object.entries(tasks)) {
  const [fid, entryLine, name] = t.entry;
  const [rel] = all.find(([p,sha]) => p.endsWith('.sol') && sha.startsWith(fid));
  const content = fs.readFileSync(path.join(root,rel),'utf8');
  const filename = id==='R1' || id==='R2' ? 'contracts/'+path.basename(rel) : path.basename(rel);
  if (!compiled.has(rel)) {
    const version = ({R1:'0-8-10',R2:'0-7-6',R3:'0-8-19',R4:'0-8-19'})[id] || '0-8-24';
    const solc = require(path.join(root,'experiments/17-generic-expansion-validation/environment/solcjs/node_modules/solc-'+version));
    const sources = Object.fromEntries(Object.entries(deps[id] || {}).map(([p,content])=>[p,{content}]));
    sources[filename] = {content};
    const out = JSON.parse(solc.compile(JSON.stringify({language:'Solidity',sources,
      settings:{outputSelection:{'*':{'':['ast']}}}})));
    assert.deepEqual((out.errors || []).filter(x=>x.severity==='error'),[]);
    compiled.set(rel,out.sources[filename].ast);
  }
  const buf = Buffer.from(content);
  const line = n => buf.subarray(0,Number(n.src.split(':')[0])).toString().split('\n').length;
  let fn;
  walk(compiled.get(rel),n=>{
    if(n.nodeType==='FunctionDefinition' && n.name===name && line(n)===entryLine) fn=n;
  });
  assert(fn,id);
  const [p] = t.parameters;
  for (const site of p.sites) {
    const [op] = site.observations[0].operands;
    let matches = 0;
    walk(fn.body,n=>{
      if(n.nodeType!=='FunctionCall' || line(n)!==site.line || n.expression.memberName!==op.operation) return;
      const arg=n.arguments[op.explicit_argument_index];
      if(p.address==='msg.sender') assert(arg.memberName==='sender' && arg.expression.name==='msg');
      else assert(arg.nodeType==='Identifier' && fn.parameters.parameters.some(q=>q.name===p.address && q.id===arg.referencedDeclaration));
      matches++;
    });
    assert.equal(matches,1,id);
    total++;
  }
}
console.log(Object.keys(tasks).length,'entries,',total,'direct argument sites verified');
