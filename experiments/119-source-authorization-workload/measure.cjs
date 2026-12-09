'use strict';

const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const {execFile, execFileSync} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const {promisify} = require('node:util');
const zlib = require('node:zlib');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {detect} = require('../116-cross-contract-source-authorization/detector.cjs');
const {buildTasks} = require('../116-cross-contract-source-authorization/task-builder.cjs');
const {route} = require('../117-source-authorization-triage/route.cjs');

const inventory = require('./inventory.json');
const runFile = promisify(execFile);
const hash = data => crypto.createHash('sha256').update(data).digest('hex');
const total = (rows, field) => rows.reduce((sum, row) => sum + row[field], 0);
const baseline = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(__dirname,
  '../117-source-authorization-triage/routing.json.gz'))));
const development = new Map(baseline.projects.map(p => [p.project_id, p]));

function measure(project) {
  const sources = loadSources(project);
  const detection = detect(sources);
  const decisions = route(sources, detection.candidates);
  const candidates = decisions.filter(row => row.lane === 'review').map(row => row.candidate);
  const packets = buildTasks(sources, {...detection, candidates}, {scopeId:project.project_id});
  const reference = development.get(project.project_id);
  const digests = packets.map(packet => ({id:packet.id, sha256:hash(JSON.stringify(packet) + '\n')}));
  if (reference) {
    assert.equal(decisions.length, reference.before);
    assert.deepEqual(digests, reference.tasks);
  }
  // Inherited entry bodies may be shared by multiple receiving contracts. Each
  // receiver remains a separate Taint task, even when its implementation is shared.
  const entries = new Set(candidates.map(c =>
    JSON.stringify([c.entry.path, c.entry.start, c.entry.end, c.abiSignature || c.signature])));
  const reasons = {};
  const review_reasons = {};
  for (const decision of decisions) {
    const counts = decision.lane === 'review' ? review_reasons : reasons;
    counts[decision.reason] = (counts[decision.reason] || 0) + 1;
  }
  const requests = packets.length ? JSON.parse(execFileSync('uv',
    ['run','--offline','python',path.join(__dirname,'verify_packets.py')], {
      input:packets.map(packet => JSON.stringify(packet)).join('\n'), encoding:'utf8',
      cwd:path.join(__dirname,'../..')
    })) : {count:0, bytes:0};
  assert.equal(requests.count, packets.length);
  return {
    project_id:project.project_id, development:Boolean(reference),
    files:sources.length, frontend_missing:detection.unresolved.filter(r => r.kind === 'source_frontend').length,
    unresolved_sites:new Set(detection.unresolved.filter(r => r.site).map(r => JSON.stringify([r.site.path,r.site.start]))).size,
    raw:decisions.length, review:requests.count, deferred:decisions.length-packets.length, reasons, review_reasons,
    request_bytes:requests.bytes,
    shared_body_groups:entries.size, incomplete:packets.filter(p => p.coverage.incomplete).length,
    evidence_chars:packets.reduce((sum, p) => sum + p.coverage.evidenceChars, 0),
    packets_sha256:hash(JSON.stringify(digests)),
  };
}

function summarize(rows) {
  const out = {bundles:rows.length, with_raw:rows.filter(r=>r.raw>0).length,
    with_review:rows.filter(r=>r.review>0).length};
  for (const field of ['files','frontend_missing','unresolved_sites','raw','review','deferred',
    'shared_body_groups','incomplete','evidence_chars','request_bytes']) out[field] = total(rows,field);
  assert.equal(out.raw, out.review + out.deferred);
  return out;
}

async function main() {
  const projects = inventory.projects;
  if (process.argv[2] === '--with-reconstructed') {
    const extras = inventory.omitted_registered_sources.filter(row => row.reason === 'reconstructed');
    const rows = [];
    for (const project of projects) {
      const additional = extras.filter(e => project.case_ids.includes(e.case_id));
      if (!additional.length) continue;
      const sources = additional.map(({path,sha256,target_scope}) => ({path,sha256,target_scope}));
      rows.push(measure({...project, source_files:project.source_files.concat(sources)}));
    }
    process.stdout.write(JSON.stringify(rows,null,2) + '\n');
    return;
  }
  if (process.argv[2] === '--batch') {
    const first = Number(process.argv[3]);
    process.stdout.write(JSON.stringify(projects.slice(first, first + 5).map(measure)));
    return;
  }
  // Separate compiler heaps every five bundles. At most two child processes run concurrently.
  const rows = [];
  for (let first = 0; first < projects.length; first += 10) {
    const batch = [first, first+5].filter(i => i < projects.length);
    const runs = await Promise.all(batch.map(i =>
      runFile(process.execPath, [__filename,'--batch',String(i)], {maxBuffer:2**22})));
    for (const run of runs) rows.push(...JSON.parse(run.stdout));
    process.stderr.write('Measured ' + rows.length + '/' + projects.length + ' bundles\n');
  }
  const dev = rows.filter(row => row.development);
  assert.equal(dev.length, development.size);
  assert.equal(new Set(rows.map(row => row.project_id)).size, projects.length);
  const result = {registry_version:inventory.registry_version, all:summarize(rows),
    development:summarize(dev), other:summarize(rows.filter(row => !row.development)), bundles:rows};
  process.stdout.write(JSON.stringify(result,null,2) + '\n');
}

main().catch(error => { console.error(error); process.exitCode = 1; });
