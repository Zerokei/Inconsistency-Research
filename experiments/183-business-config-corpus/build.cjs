'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const path = require('node:path');
const {compile,sourceUnit,root} = require('../75-authority-slot-writes/source.cjs');
const {sha} = require('../73-smt-path-feasibility/ast.cjs');
const {analyze} = require('../180-business-config-address/detector.cjs');
const {entryFacts} = require('../182-business-config-compiler-facts/build.cjs');
const {documents} = require('./packet.cjs');
const prior = require('../182-business-config-compiler-facts/inputs.json');
const question = Object.values(prior)[0].question;

function inspect(item) {
  const bytes = fs.readFileSync(path.join(root,item.path));
  assert.equal(sha(bytes),item.sha);
  const code = bytes.toString('utf8'), version = item.version;
  const status = {project:item.project,source:item.sha,version, scope:item.production, keys:[]};
  if (!item.production.length) return {status:{...status,state:'dependency_only'},packets:{},entries:[]};
  const tree = version && compile(version,code);
  if (!tree) return {status:{...status,state:'no_typed_ast'},packets:{},entries:[]};
  const deps = item.target_scope?.dependency_only_sections || [];
  const u = sourceUnit({sha:item.sha, businessTargets:item.production, project:item.sha, cases:[],
    revisions:[], added:false, dependency_only:deps}, bytes, tree,'typed');
  for (const name of item.production) {
    const c = tree.nodes.find(n=>n.nodeType==='ContractDefinition' && n.name===name);
    assert.ok(c && !deps.some(d => d.contracts.includes(name)),'invalid host '+name);
  }
  const grouped = new Map();
  for (const r of analyze([u]).B) {
    const key=sha(JSON.stringify([u.sha,r.instance,r.entryLine,r.entry]));
    if(!grouped.has(key)) grouped.set(key,[]);
    grouped.get(key).push(r);
  }
  const packets={},entries=[];
  for(const [key,rows] of grouped) {
    const {instance,entryLine,entry}=rows[0];
    const observations={instance,entry:[u.sha.slice(0,12),entryLine,entry],
      fields:rows.map(r=>({field:r.field,declaration:r.declaration[1],write:r.writeLine,
        uses:r.uses.map(s=>({function:s.function,line:s.line}))}))};
    const host=tree.nodes.find(n=>n.nodeType==='ContractDefinition' && n.name===instance);
    packets[key]={question,observations,documents:documents(u,host,code),
      compiler_entry:entryFacts(u,version,instance,entryLine,entry)};
    if (prior[key]) assert.deepEqual(packets[key],prior[key]);
    entries.push({key,source:u.sha,project:item.project,instance,entry,entryLine,
      fields:rows.map(r=>r.field),triage:[...new Set(rows.map(r=>r.status))]});
  }
  return {status:{...status,state:'typed',keys:Object.keys(packets)},packets,entries};
}
if (require.main === module) {
  const units=require('./units.json');
  const out=units.slice(Number(process.argv[2]),Number(process.argv[3])).map(inspect);
  process.stdout.write(JSON.stringify(out));
}
