# Independent authorization research

User instruction, effective 2026-10-22: authorization models and research patterns
may evolve freely to improve vulnerability detection and reduce false positives.
The user's existing vulnerability classifications must not be overwritten.

- Keep research definitions, annotations, evaluation decisions, and results in
  this experiment. A research annotation is not a website classification.
- Treat `vulnerability-atlas/`, frozen `datasets/`, and earlier experiment results
  as read-only references. Never call the website classification updater, build,
  preview, publish, or synchronization tools as a side effect of this research.
- Keep the user's labels only in immutable reference snapshots. Never copy a
  research verdict back into that source of truth, even when it disagrees.
- A later change in the live reference is not permission to refresh a snapshot
  in place. Save a new reference version and document the comparison instead.
- `excluded` does not mean a verified clean negative. Distinguish scope exclusions,
  disproved claims, missing evidence, and policy disputes before evaluation.
- The seed cases have already been discussed with known outcomes. They are
  development evidence, not blind detection results or a held-out benchmark.
- B1–B7 are provisional. Record model versions and direct-versus-propagated
  failures; do not force examples into an obsolete definition.
- Preserve all detector candidates, failed runs, abstentions, and evaluation
  disagreements. Do not report precision, recall, or FP reductions until measured.
- Run Python with `uv run`. The verifier is offline, read-only, and must never
  invoke a model or modify the user's classification state.
- Before a detector run, freeze the model/prompt, source input, threat model,
  evaluation protocol, model settings, and budget in a versioned run record.
- Read this experiment's `CONTINUE.md` before resuming. Save work as a checkpoint
  containing the manifest, documentation, reference provenance, and results.
