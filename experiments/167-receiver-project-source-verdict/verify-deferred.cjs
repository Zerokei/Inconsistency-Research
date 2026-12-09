'use strict';

// A deferred packet leaves the queue before 149 attaches its declaration comments.
// Compare each representation at its actual stage and preserve the submitted receipt.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {build, enrich} = require('../149-receiver-declaration-evidence/build.cjs');
const settings = require('./manifest.json');
const inventory = require('../119-source-authorization-workload/inventory.json');
const [expected] = require('../166-receiver-project-source-context/target-packets.json');
const root = path.resolve(__dirname, '../..');
const bytes = name => fs.readFileSync(path.join(root, name));
const hash = data => createHash('sha256').update(data).digest('hex');

for (const [name, digest] of Object.entries(settings.hashes)) assert.equal(hash(bytes(name)), digest, name);
const extra = settings.source_supplement;
assert.equal(hash(bytes(extra.path)), extra.sha256);
const sources = loadSources(inventory.projects.find(p => p.project_id === extra.project));
sources.push({path: extra.path, sha256: extra.sha256, text: bytes(extra.path).toString(), target_scope: null});
const directory = path.join(__dirname, 'decider-receipts');
const output = build(extra.project, sources, {mode: 'apply', live: false, receipts: directory});
assert.equal(output.decider.decisions.length, 1);
const [decision] = output.decider.decisions;
const receipt = JSON.parse(fs.readFileSync(path.join(directory, decision.task_id + '.json')));
assert.equal(decision.task_id, settings.route.task);
assert.equal(decision.status, 'answered');
assert.equal(decision.request_sha256, settings.route.decider_request_sha256);
assert.equal(receipt.request_sha256, decision.request_sha256);
assert.equal(receipt.response.answers.route.choice, decision.choice);
assert.equal(decision.route, 'defer');
assert.equal(output.packets.length, 0);
assert.equal(output.decider.deferredPackets.length, 1);
const [deferred] = output.decider.deferredPackets;
const [enriched] = enrich([deferred], sources);
assert.deepEqual(enriched, expected);
assert.equal(hash(JSON.stringify(enriched)), settings.route.packet_sha256);
assert.equal(fs.readdirSync(path.join(__dirname, 'receipts')).filter(name => name.endsWith('.json')).length, 0);
const answer = receipt.response.answers.route;
const result = {task: decision.task_id, request_sha256: decision.request_sha256, choice: decision.choice,
  route: decision.route, confidence: answer.confidence, probabilities: answer.probabilities,
  decider_evidence_items: deferred.coverage.evidenceItems, enriched_evidence_items: enriched.coverage.evidenceItems,
  queued: output.packets.length, taint_calls: 0, cohort: {registered: {TP: 0, FN: 2}, supplemented: {TP: 0, FN: 2}}};
console.log(JSON.stringify(result, null, 2));
