# Explicit-data root component aggregation

This helper reads only the four JSON files explicitly supplied by its caller. It does not discover saved requests, inspect contract source, read a case database, call a detector, or determine any finding's truth. Its target and precision formulas follow the immutable supplement `tools/aggregate_v2.py`. Input validation additionally rejects missing/duplicate identities, identity/split mismatches, malformed independent component judgments, duplicate JSON object keys, and nonfinite JSON constants.

```text
UV_CACHE_DIR=/private/tmp/authorization-obligations-uv-cache uv run --offline --no-sync python -B \
  experiments/09-authorization-obligations/runs/20261023T021245Z-adjudication-closeout/tools/aggregate_root_components_v1.py \
  --study supplied-study.json --raw supplied-raw.json \
  --candidates supplied-candidate-rows.json --targets supplied-target-rows.json \
  --output new-aggregate.json --on-conflict raise
```

The output file must not already exist. The helper hashes the exact four byte sequences it parses. The library API is `evaluate(study, raw, candidate_rows, target_rows, *, on_conflict='record')`; arguments are not mutated.

- `study`: object with `cases` and `final_requests` arrays, following `aggregate_v2` identities and source bindings. Each final request has one `request_id`, `input_id`, `arm` (`baseline` or `obligations`), and `split`. Only one final request may exist per input/arm. Family and input split checks cover all supplied cases/requests. Eligible target rows use `verified_pair` or `verified_buggy_only`; original eligibility values are never rewritten.
- `raw`: explicit object keyed by request ID, each value containing `metadata` and `parsed`. Parsed findings have unique nonempty `id` values within each request. Non-final attempts may be supplied for the cost ledger; they do not enter final candidate/target counts. Failed or noncompleted final outputs cannot yield a decided target state.
- `candidate_rows`: array with one final row per original `(request_id, finding_id)`, requiring `verdict` and `rationale`. Supported verdicts are `confirmed_true`, `confirmed_false`, `unresolved`. Optional `root_cause_group` follows the legacy normalization: absent/null/blank falls back to the original finding ID. Optional `labels` is an annotation list and never creates units.
- `target_rows`: explicit decisions with `request_id`, `case_id`, `reported` (`true`, `false`, or `null`), `rationale`, and optional `supporting_finding_ids`. Positive target decisions require actual raw candidate IDs; negative decisions cannot cite matching IDs. A `version` field disambiguates cases with the same input ID in both source slots. Optional `supporting_root_components` binds references `{finding_id, root_cause_group}` to supplied reviewed components. Identity checks do not infer target truth from component truth; the caller remains responsible for adjudicated target decisions.

To split one original finding into independent units, add a nonempty `root_components` array to its candidate row:

```json
{
  "request_id": "request-1",
  "finding_id": "finding-1",
  "verdict": "unresolved",
  "rationale": "Original compound finding, supplied by the reviewer.",
  "root_components": [
    {
      "component_id": "member-1",
      "root_cause_group": "root-one",
      "verdict": "confirmed_true",
      "rationale": "Independent supplied judgment for member one.",
      "labels": ["label-a", "label-b"]
    },
    {
      "component_id": "member-2",
      "root_cause_group": "root-two",
      "verdict": "unresolved",
      "rationale": "Independent supplied judgment remains unresolved."
    }
  ]
}
```

Every component requires its own nonempty root identity, verdict and rationale. It never inherits the original finding's verdict. Component IDs are optional but, when present, must be unique within the original finding. Same-request assertions sharing a root group form one unit, even across original findings. The same group name in another request remains a separate unit. Duplicate labels never multiply units. Explicit empty component arrays are rejected so they cannot silently remove findings.

`candidate_precision` and `deduplicated_candidates` use component roots. `root_component_assertions` preserves all component memberships. `original_findings`/`original_finding_precision` preserve one unit per original finding; `legacy_deduplicated_candidates`/`legacy_candidate_precision` preserve the previous original-root grouping. All three views remain visible; a changed unit of analysis must not be presented as an unchanged metric.

Different verdicts within one request/root produce an explicit conflict with every observed verdict/member. In `record` mode the group's effective value is U and `audit.complete_without_conflicts` is false. Its conservative U contribution is visible in precision bounds, not a resolved judgment. `--on-conflict raise` raises `AggregationConflict` carrying structured conflicts and is recommended for a final reconciled aggregate. Legacy-side conflicts are also retained; no stream silently selects T or F.

Unknown candidate judgments remain U. Missing target decisions, explicit nulls, failed calls, incomplete outputs, and unavailable source versions remain unknown; they never become TN. Precision is T/(T+F), coverage is (T+F)/(T+F+U), and bounds are T/all through (T+U)/all. A zero denominator yields JSON null. Repaired-target false-alarm rates apply only to explicitly adjudicated verified pairs; this is not a whole-project FPR. Planned target/pair denominators remain fixed when outcomes are unknown.

The fixture runner uses only fabricated, in-memory generic data. It imports the old Python aggregation module solely for formula parity; it never invokes that module's directory-scanning CLI. `aggregate_root_components_fixtures.v1.json` records the first 65-fixture run. The later `aggregate_root_components_fixtures.v2.json` binds the final module hash and additionally checks strict serialized-JSON parsing. Both records are retained.

This task provides data plumbing only. It does not complete any pending source-based second review. The separately recorded service safety-filter event is a parent-reported review-orchestration failure, not a new detector attempt or a change to previous detector outputs.
