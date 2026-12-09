'use strict';
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const fields = require('./inputs.json');
const inventory = require('../119-source-authorization-workload/inventory.json');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {makeFeatures} = require('./features.cjs');

function profile(project) {
  const {views} = parseSources(loadSources(project));
  const analyze = makeFeatures(views);
  return fields.filter(r=>r.project_id===project.project_id).map(row=>{
    const span = row.receiverDeclaration;
    const view = views.find(v=>v.path===span.path);
    const receiver = view?.tree.nodes.find(node=>node.nodeType==='ContractDefinition' &&
      node.name===row.receiver && view.location(node).start===span.start);
    assert.ok(receiver,row.id);
    return {id:row.id,project_id:project.project_id,
      features:analyze({...row,receiverDeclaration:view.location(receiver)})};
  });
}

const active = inventory.projects.filter(p=>fields.some(r=>r.project_id===p.project_id));
if (process.argv[2]==='--batch') {
  const offset = Number(process.argv[3]);
  process.stdout.write(JSON.stringify(active.slice(offset,offset+4).flatMap(profile)));
} else {
  const rows = [];
  for (let i=0; i<active.length; i+=4) {
    const batch=execFileSync(process.execPath,[__filename,'--batch',String(i)],{encoding:'utf8',maxBuffer:2**23});
    rows.push(...JSON.parse(batch));
  }
  assert.deepEqual(rows.map(r=>r.id),fields.map(r=>r.id));
  process.stdout.write(JSON.stringify(rows,null,2)+'\n');
}
