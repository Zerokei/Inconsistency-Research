'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const zlib = require('node:zlib');
const census = require('../119-source-authorization-workload/results.json');

function totals(projects) {
  const items = projects.flatMap(project => project.items);
  const count = test => items.filter(test).length;
  const forward = t => t.matched_edges.some(e => e.forward);
  const reverse = t => t.matched_edges.some(e => e.reverse);
  return {
    bundles:projects.length, baseline:items.length,
    forward:count(forward), reverse:count(reverse),
    both_in_task:count(t => forward(t) && reverse(t)),
    both_on_edge:count(t => t.matched_edges.some(e => e.forward && e.reverse)),
    either:count(t => t.retained), strong:count(t => t.strong),
    clue_only:count(t => t.retained && !t.strong), deferred:count(t => !t.retained),
  };
}

function summarize(result) {
  const {projects} = result;
  assert.equal(result.registry_version,census.registry_version);
  assert.deepEqual(projects.map(p=>p.project_id),census.bundles.map(p=>p.project_id));
  const dev = new Set(census.bundles.filter(p=>p.development).map(p=>p.project_id));
  for (const [i, project] of projects.entries()) {
    assert.equal(project.items.length,census.bundles[i].review);
    assert.equal(new Set(project.items.map(t=>t.id)).size,project.items.length);
    for (const t of project.items) {
      assert.equal(t.retained,t.matched_edges.length>0);
      assert.equal(t.strong,t.matched_edges.some(e=>e.strong_forward||e.strong_reverse));
      for (const e of t.matched_edges) {
        assert.ok(t.edge_keys.includes(e.key));
        assert.ok(e.forward || e.reverse);
      }
    }
  }
  const all = totals(projects);
  assert.equal(all.either,all.forward + all.reverse - all.both_in_task);
  return {all, development:totals(projects.filter(p=>dev.has(p.project_id))),
    other:totals(projects.filter(p=>!dev.has(p.project_id))),
    projects:projects.map(p=>({project_id:p.project_id,...totals([p])}))};
}

if (require.main === module) {
  const input = process.argv[2];
  const bytes = fs.readFileSync(input);
  const result = JSON.parse(input.endsWith('.gz') ? zlib.gunzipSync(bytes) : bytes);
  console.log(JSON.stringify(summarize(result),null,2));
}
