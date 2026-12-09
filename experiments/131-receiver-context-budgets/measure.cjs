'use strict';

const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const path = require('node:path');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {detect} = require('../116-cross-contract-source-authorization/detector.cjs');
const {buildTasks} = require('../116-cross-contract-source-authorization/task-builder.cjs');
const inventory = require('../119-source-authorization-workload/inventory.json');
const routing = require('../128-receiver-exclusion-proofs/routing.json');
const baseline = require('../130-receiver-task-builder/results.json');

const variants = {
  current: {},
  excerpt: {maxExcerptChars: 48000},
  items: {maxEvidenceItems: 512},
  ancestors: {maxAncestorsPerEdge: 32},
  combined: {maxExcerptChars: 48000, maxEvidenceItems: 512, maxAncestorsPerEdge: 32},
};
const primary = routing.filter(r => r.lane === 'review');
const projects = inventory.projects.filter(p => primary.some(r => r.project_id === p.project_id));

function measureProject(project) {
  const expected = primary.filter(r => r.project_id === project.project_id);
  const sources = loadSources(project);
  const candidates = detect(sources).candidates.filter(c =>
    expected.some(r => r.signature === c.signature && r.receiver === c.receiver));
  const rows = new Map(expected.map(r => [r.id, {id: r.id, variants: {}}]));
  for (const [name, budgets] of Object.entries(variants)) {
    const packets = buildTasks(sources, {candidates}, {
      scopeId: project.project_id, maxDependencies: Number.MAX_SAFE_INTEGER, ...budgets,
    }).filter(p => rows.has(p.id));
    assert.deepEqual(packets.map(p => p.id), expected.map(r => r.id));
    const sizes = execFileSync('uv', ['run', '--offline', 'python', path.join(__dirname, 'request_sizes.py')], {
      input: packets.map(p => JSON.stringify(p)).join('\n'), encoding: 'utf8',
    }).trim().split('\n').map(line => JSON.parse(line));
    assert.equal(sizes.length, packets.length);
    for (const [index, packet] of packets.entries()) {
      const coverage = packet.coverage;
      assert.equal(coverage.evidenceChars, packet.evidence.reduce((n, e) => n + e.source.length, 0));
      if (name === 'current') {
        const frozen = baseline.primary.find(p => p.id === packet.id);
        assert.equal(createHash('sha256').update(JSON.stringify(packet) + '\n').digest('hex'), frozen.packet_sha256);
        assert.equal(sizes[index].sha256, frozen.decider_request_sha256);
      }
      rows.get(packet.id).variants[name] = {
        source_chars: coverage.evidenceChars, request_bytes: sizes[index].bytes,
        request_sha256: sizes[index].sha256, complete: !coverage.incomplete,
      };
    }
  }
  return [...rows.values()];
}

function measureAll() {
  const rows = projects.flatMap((_, index) => JSON.parse(execFileSync(process.execPath,
    [__filename, String(index)], {encoding: 'utf8'})));
  rows.sort((a, b) => a.id.localeCompare(b.id));
  assert.deepEqual(rows.map(r => r.id), baseline.primary.map(p => p.id));
  const summary = {};
  for (const name of Object.keys(variants)) {
    const values = rows.map(r => r.variants[name]);
    summary[name] = {
      complete: values.filter(v => v.complete).length,
      changed_requests: rows.filter(r => r.variants[name].request_sha256 !== r.variants.current.request_sha256).length,
      source_chars: values.reduce((n, v) => n + v.source_chars, 0),
      request_bytes: values.reduce((n, v) => n + v.request_bytes, 0),
      largest_source_chars: Math.max(...values.map(v => v.source_chars)),
    };
  }
  return {registry_version: 235, count: rows.length, budgets: variants, summary, rows};
}

const result = process.argv[2] === undefined ? measureAll() : measureProject(projects[Number(process.argv[2])]);
console.log(JSON.stringify(result, null, 2));
