'use strict';

const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const inventory = require('./inventory.json');

const batchSize = 8;

function countModes(project) {
  const sources = loadSources(project);
  const {views, unresolved} = parseSources(sources);
  const typed = views.filter(view => view.mode === 'typed').length;
  const syntax = views.filter(view => view.mode === 'syntax').length;
  const missing = unresolved.length;
  assert.equal(typed + syntax + missing, sources.length, project.project_id);
  return {project_id:project.project_id, typed, syntax, missing};
}

if (process.argv[2] === '--batch') {
  const start = Number(process.argv[3]);
  assert(Number.isSafeInteger(start) && start >= 0 && start < inventory.projects.length);
  const bundles = inventory.projects.slice(start, start + batchSize);
  process.stdout.write(JSON.stringify(bundles.map(countModes)));
} else {
  const bundles = [];
  // Recycle compiler heaps between batches and retain only per-bundle counts.
  for (let start = 0; start < inventory.projects.length; start += batchSize) {
    const batch = execFileSync(process.execPath, [__filename, '--batch', String(start)], {encoding:'utf8'});
    bundles.push(...JSON.parse(batch));
  }
  assert.equal(new Set(bundles.map(row => row.project_id)).size, inventory.projects.length);
  const result = {registry_version:inventory.registry_version, bundles};
  process.stdout.write(JSON.stringify(result,null,2) + '\n');
}
