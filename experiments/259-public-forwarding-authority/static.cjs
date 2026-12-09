'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {gunzipSync} = require('node:zlib');
const {sha} = require('../73-smt-path-feasibility/ast.cjs');
const {runPlan} = require('../71-forwarding-census/v5/smt/v2/run.cjs');
const {compileContext, loadContexts} = require('../71-forwarding-census/v5/smt/v2/compile-context.cjs');
const {assess} = require('./authority.cjs');

function run() {
  const upstream = path.join(__dirname, '../71-forwarding-census/v5/smt/v2');
  const raw = fs.readFileSync(path.join(upstream, 'run-1/results.json.gz'));
  assert.equal(sha(raw), 'f3910aa40cf3677c49adca76b69e9796cb1c92b08bf60cf32cdda4e4021d7e4c');
  const {scope, selected} = runPlan();
  const statuses = new Map(JSON.parse(gunzipSync(raw)).paths.map(p => [p.id, p.status]));
  const pinned = loadContexts(require(path.join(upstream, 'manifest.json')));
  const cache = new Map();
  const entries = new Map();
  for (const row of selected) {
    const status = statuses.get(row.id);
    assert.ok(['infeasible', 'conditional', 'unknown'].includes(status));
    if (status === 'infeasible') continue;
    const {entry} = row;
    if (!entries.has(entry.candidate_key)) entries.set(entry.candidate_key, {
      source: entry.source_sha256, line: entry.start_line, signature: entry.signature, paths: [],
    });
    const units = scope.units.filter(u => u.project === entry.project);
    const frames = row.witness.call_path;
    const spots = [];
    for (const [i, f] of frames.entries()) {
      const key = entry.project + '/' + f.source_sha256;
      if (!cache.has(key)) {
        const unit = units.find(u => u.sha === f.source_sha256);
        cache.set(key, compileContext(unit, units, pinned));
      }
      const ctx = cache.get(key);
      if (ctx.error) break;
      try {
        spots.push(ctx.locate(f, i === frames.length - 1));
      } catch (error) {
        if (!/^source_(function|callsite)_unresolved/.test(error.message)) throw error;
        break;
      }
    }
    const result = spots.length === frames.length ? assess(spots) :
      {decision: 'review', reason: 'source_unresolved'};
    entries.get(entry.candidate_key).paths.push({id: row.id, ...result});
  }
  return [...entries.values()].map(entry => ({
    ...entry, decision: entry.paths.some(p => p.decision === 'review') ? 'review' : 'exclude',
  }));
}

if (require.main === module) process.stdout.write(JSON.stringify(run(), null, 2) + '\n');
