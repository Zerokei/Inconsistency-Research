'use strict';

const {detect} = require('../116-cross-contract-source-authorization/detector.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {buildTasks} = require('../116-cross-contract-source-authorization/task-builder.cjs');
const {route} = require('../117-source-authorization-triage/route.cjs');
const {classify} = require('../120-source-authorization-address-relation/triage.cjs');
const {makeGate} = require('../128-receiver-exclusion-proofs/gate.cjs');
const {postBuild} = require('../129-post-builder-decider/build.cjs');

function build(projectId, sources, {includeSecondary = false, ...deciderOptions} = {}) {
  const first = route(sources, detect(sources).candidates)
    .filter(row => row.lane === 'review').map(row => row.candidate);
  const relations = classify(sources, first);
  const candidates = first.filter((_, index) => relations[index].retained);
  const gate = makeGate(candidates.length ? parseSources(sources).views : []);
  const decisions = candidates.map(gate);

  function packetsFor(lane) {
    const selected = candidates.filter((_, index) => decisions[index].lane === lane);
    // The archived packer takes a safe integer. This admits every dependency
    // record representable in its JS collections, retaining all source budgets.
    return buildTasks(sources, {candidates: selected}, {
      scopeId: projectId,
      maxDependencies: Number.MAX_SAFE_INTEGER,
    });
  }

  const result = {decisions, packets: packetsFor('review')};
  if (includeSecondary) result.secondaryPackets = packetsFor('secondary');
  return postBuild(result, deciderOptions);
}

module.exports = {build};
