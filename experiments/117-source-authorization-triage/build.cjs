'use strict';
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {parseArgs} = require('node:util');
const base = '../116-cross-contract-source-authorization';
const {loadSources} = require(base + '/build.cjs');
const {detect} = require(base + '/detector.cjs');
const {buildTasks} = require(base + '/task-builder.cjs');
const {route} = require('./route.cjs');

function sha(bytes) { return crypto.createHash('sha256').update(bytes).digest('hex'); }
function tally(rows, key) {
  return rows.reduce((acc, row) => { acc[row[key]] = (acc[row[key]] || 0) + 1; return acc; }, {});
}

function build(project, sources, onTask) {
  const detection = detect(sources);
  const routed = route(sources, detection.candidates);
  const review = routed.filter(row => row.lane === 'review').map(row => row.candidate);
  const tasks = buildTasks(sources, {...detection, candidates:review}, {scopeId:project.project_id});
  for (const task of tasks) onTask?.(task);
  return {
    project_id: project.project_id, before:routed.length, review:tasks.length,
    deferred:routed.length-tasks.length, ambiguous_only:routed.filter(r => r.ambiguous).length,
    reasons:tally(routed, 'reason'),
    routes:routed.map(({candidate, ...decision}) => ({
      receiver:candidate.receiver, signature:candidate.signature, entry:candidate.entry,
      receiverDeclaration:candidate.receiverDeclaration, ...decision
    })),
    tasks:tasks.map(task => ({id:task.id, sha256:sha(JSON.stringify(task)+'\n')}))
  };
}

function main() {
  const {values} = parseArgs({options:{out:{type:'string'},packets:{type:'boolean'}}});
  if (!values.out) throw Error('Usage: node build.cjs --out NEW_DIRECTORY [--packets]');
  const inventory = fs.readFileSync(path.resolve(__dirname,base,'inventory.json'));
  const cfg = require('./manifest.json');
  assert.equal(sha(inventory),cfg.inventory_sha256);
  const tmpParent = path.dirname(path.resolve(values.out));
  fs.mkdirSync(tmpParent,{recursive:true});
  if (fs.existsSync(values.out)) throw Error('Output directory already exists');
  const tmp = fs.mkdtempSync(path.resolve(values.out)+'.partial-');
  try {
    const projects = [];
    if(values.packets) fs.mkdirSync(path.join(tmp,'packets'));
    for (const project of JSON.parse(inventory).projects) {
      projects.push(build(project, loadSources(project), task => {
        if(values.packets) fs.writeFileSync(path.join(tmp,'packets',task.id+'.json'),JSON.stringify(task)+'\n',{flag:'wx'});
      }));
    }
    const report = {experiment:117, registry_version:cfg.registry_version, projects};
    fs.writeFileSync(path.join(tmp,'routing.json'),JSON.stringify(report,null,2)+'\n');
    fs.renameSync(tmp, path.resolve(values.out));
    console.table(projects.map(({project_id,before,review,deferred})=>({project_id,before,review,deferred})));
  } catch(error) {
    fs.rmSync(tmp,{recursive:true,force:true}); throw error;
  }
}
if(require.main === module) main();
module.exports = {build};
