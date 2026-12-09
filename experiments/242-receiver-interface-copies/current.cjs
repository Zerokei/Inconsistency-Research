'use strict';
// Compare the current registry with the historical corpus on the same project partition.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {gunzipSync} = require('node:zlib');
const {createHash} = require('node:crypto');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {screen, original, repaired} = require('./build.cjs');
const inventory = require('../119-source-authorization-workload/inventory.json');
const corpus = require('./corpus.json');
const root = path.resolve(__dirname, '../..');
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const old = JSON.parse(gunzipSync(fs.readFileSync(path.join(root, inventory.registry_snapshot))));
const bytes = gunzipSync(fs.readFileSync(path.join(__dirname,'registry-252.json.gz')));
const current = JSON.parse(bytes);
const production = r => !['public-reproduction','reconstructed'].includes(r.source_provenance);
const cases = registry => new Map(registry.cases.filter(c => c.status === 'classified').map(c => [c.case_id,c.source_files]));
const before = cases(old), after = cases(current);
assert.deepEqual([...before.keys()].sort(),[...after.keys()].sort());
const totals = structuredClone(corpus.totals);
const rerun = [];
function sets(rows) {
  const result = {raw:new Set(),edges:new Set(),primary:new Set()};
  for (const {candidate:c, stage} of rows) {
    const id = [c.receiver,c.signature,c.entry.path,c.entry.start];
    result.raw.add(JSON.stringify(id));
    if (stage === 'review') result.primary.add(JSON.stringify(id));
    for (const e of c.edges) result.edges.add(JSON.stringify([id,e.caller,e.signature,e.site.path,e.site.start,e.site.end]));
  }
  return result;
}
for (const project of inventory.projects) {
  const extra = [];
  for (const id of project.case_ids) {
    const currentFiles = after.get(id);
    for (const f of before.get(id)) assert.deepEqual(currentFiles.find(r => r.path === f.path),f);
    extra.push(...currentFiles.filter(r => production(r) && !before.get(id).some(f => f.path === r.path)));
  }
  if (!extra.length) continue;
  const files = [...project.source_files];
  for (const f of extra) {
    const spec = {path:f.path, sha256:f.sha256,target_scope:f.target_scope ?? null};
    if (!files.some(r => r.sha256===spec.sha256 && JSON.stringify(r.target_scope)===JSON.stringify(spec.target_scope)))
      files.push(spec);
  }
  const sources = loadSources({...project,source_files:files});
  const prior = corpus.projects.find(r=>r.project===project.project_id);
  const left = sets(screen(sources,original.detect(sources).candidates));
  const right = sets(screen(sources,repaired.detect(sources).candidates));
  const row = {project:project.project_id,supplement:extra.map(r=>({path:r.path,sha256:r.sha256})),counts:{}};
  for (const k of Object.keys(left)) {
    const values = {before:left[k].size, after:right[k].size, added:[...right[k]].filter(x=>!left[k].has(x)).length,
      removed:[...left[k]].filter(x=>!right[k].has(x)).length};
    row.counts[k] = values;
    for (const [metric,value] of Object.entries(values))
      totals[metric][k] += value - (Array.isArray(prior[metric][k]) ? prior[metric][k].length : prior[metric][k]);
  }
  rerun.push(row);
}
console.log(JSON.stringify({registry_version:current.registry_version, manifest_sha256:sha(bytes), cases:after.size,
  projects:inventory.projects.length, inherited_corpus_sha256:sha(fs.readFileSync(path.join(__dirname,'corpus.json'))),
  rerun,totals}, null,2));
