'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {execFileSync} = require('node:child_process');
const {gzipSync, gunzipSync} = require('node:zlib');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const v1 = require('../135-always-passing-auth/detector.cjs');
const v2 = require('./detector.cjs');
const {packet} = require('../135-always-passing-auth/build.cjs');
const cfg = require('./manifest.json');

function pinned(file, digest) {
  const bytes = fs.readFileSync(path.resolve(__dirname, file));
  assert.equal(createHash('sha256').update(bytes).digest('hex'), digest, file);
  return bytes;
}
const inventory = JSON.parse(pinned(cfg.inventory,cfg.inventory_sha256));
const baseline = JSON.parse(pinned(cfg.baseline,cfg.baseline_sha256));
for (const name of ['build.cjs','detector.cjs','proof.cjs','prompt.txt','taint.py'])
  pinned('../135-always-passing-auth/' + name, baseline.files[name]);
const oldRows = JSON.parse(gunzipSync(pinned('../135-always-passing-auth/candidates.json.gz',baseline.files['candidates.json.gz'])));
const snapshot = gunzipSync(fs.readFileSync(path.resolve(__dirname,cfg.registry_snapshot)));
assert.equal(createHash('sha256').update(snapshot).digest('hex'),cfg.registry_sha256);

function resultFor(project, views, detector) {
  const result = detector.detect(views);
  const tasks = result.candidates.map(c => packet(c,result,views,project));
  const sites = [];
  for (const c of result.candidates) {
    for (const check of c.checks) sites.push({path:c.site.view.path,src:check.node.src,
      line:c.site.view.location(check.node).startLine,reason:check.reason});
  }
  return {counts:result.counts,tasks,sites};
}
function build(project) {
  const {views,unresolved} = parseSources(loadSources(project));
  const old = resultFor(project,views,v1);
  const frozen = oldRows.find(r => r.project === project.project_id);
  assert.deepEqual(old.counts,frozen.counts);
  assert.deepEqual(old.tasks,frozen.tasks);
  assert.equal(views.length,frozen.files);
  assert.equal(unresolved.length,0);
  const current = resultFor(project,views,v2);
  for (const count of ['modifiers','require','ifRevert','ignoredIdentity'])
    assert.equal(current.counts[count],old.counts[count],count);
  return {project:project.project_id,files:views.length,...current,baselineSites:old.sites};
}
if (require.main === module) {
  if (process.argv[2] === '--batch') {
    const start = Number(process.argv[3]);
    process.stdout.write(JSON.stringify(inventory.projects.slice(start,start+4).map(build)));
  } else if (process.argv[2] === '--out') {
    const bundles = [];
    for (let i=0;i<inventory.projects.length;i+=4) {
      const batch = execFileSync(process.execPath,[__filename,'--batch',String(i)],{maxBuffer:200*1024*1024});
      bundles.push(...JSON.parse(batch));
      console.error('Verified v1 and ran v2 on',bundles.length,'/',inventory.projects.length,'bundles');
    }
    assert.deepEqual(bundles.map(r=>r.project),inventory.projects.map(p=>p.project_id));
    fs.writeFileSync(process.argv[3],gzipSync(JSON.stringify(bundles)),{flag:'wx'});
  } else throw Error('Expected --out <new file>');
}
module.exports = {build};
