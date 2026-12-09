const { check } = require('./73-check.cjs');
const { Projection } = require('./73-slice.cjs');
const { Conditions } = require('./71-conditions.cjs');

function evaluate(spots, budget) {
  // The original prefix query is run independently of all new assumptions.
  const base = check(new Projection().path(spots), budget);
  const reader = new Conditions(budget);
  const slice = reader.path(spots);
  const assumed = [...reader.assumedReceivers.values()];
  const conditionalBinding = spots.some((s) => s.frame.dispatch && s.frame.dispatch.binding !== 'explicit_new');
  const full = slice.terms.length || slice.complete ? check(slice, budget) : null;
  let status;
  let reason;
  if (base.status === 'infeasible') {
    status = 'infeasible';
    reason = 'prefix_proof';
  } else if (full?.status === 'infeasible') {
    const assumedProof = assumed.length || conditionalBinding;
    status = assumedProof ? 'unknown' : 'infeasible';
    reason = assumedProof ? 'conditional_incompatibility' : 'enhanced_proof';
  } else if (slice.gap || full?.local_model !== 'consistent') {
    status = 'unknown';
    reason = slice.gap || full?.reason || 'no_formula';
  } else if (slice.guards.length || slice.events.some((e) => e.kind === 'condition')) {
    status = 'conditional';
    reason = 'compatible_necessary_conditions';
  } else {
    status = 'unknown';
    reason = 'no_source_condition';
  }
  return {
    status, reason, complete: slice.complete, gap: slice.gap, assumed_receivers: assumed,
    conditional_binding: conditionalBinding,
    base: { status: base.status, reason: base.reason, queries: base.queries, formula_sha256: base.harness_sha256 },
    verdict: full?.reason || null, formula_sha256: full?.harness_sha256 || null,
    enhanced_queries: full?.queries || 0, queries: base.queries + (full?.queries || 0),
    guards: slice.guards.map(({ at, expression, stage }) => ({ at, expression, stage })),
    events: slice.events.filter((e) => ['selected_iteration_checked', 'condition', 'resolved_helper',
      'abstract_condition', 'loop_summary', 'assembly_abort'].includes(e.kind)),
    modifiers: slice.frames.flatMap((f, index) => f.modifiers.map((mod) => ({ index, ...mod }))),
  };
}

module.exports={evaluate};
