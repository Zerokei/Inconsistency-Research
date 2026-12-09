'use strict';

const original = require('./116-detector.cjs');
const repaired = require('./242-detector.cjs');
const {parseSources} = require('./116-source-ast.cjs');
const {buildTasks} = require('./116-task-builder.cjs');
const {route} = require('./117-route.cjs');
const {classify} = require('./120-triage.cjs');
const {makeGate} = require('./128-gate.cjs');

function screen(sources, candidates) {
  const rows = route(sources, candidates);
  const first = rows.filter(r => r.lane === 'review');
  const relations = classify(sources, first.map(r => r.candidate));
  const gate = relations.some(r => r.retained) ? makeGate(parseSources(sources).views) : null;
  const stages = new Map(first.map((r, i) => [r, relations[i].retained
    ? gate(r.candidate).lane : 'no_address_relation']));
  return rows.map(r => ({candidate: r.candidate, stage: stages.get(r) || 'initial_defer'}));
}

function packets(project, sources, candidates) {
  return buildTasks(sources, {candidates}, {scopeId: project, maxDependencies: Number.MAX_SAFE_INTEGER,
    maxExcerptChars: 48000, maxEvidenceItems: 512, maxAncestorsPerEdge: 32});
}

function build(project, sources) {
  const rows = screen(sources, repaired.detect(sources).candidates);
  return {rows, packets: packets(project, sources, rows.filter(r => r.stage === 'review').map(r => r.candidate))};
}

module.exports = {build, screen, packets, original, repaired};
