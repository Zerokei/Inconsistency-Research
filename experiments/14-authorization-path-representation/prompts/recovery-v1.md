# Source-only authorization-path recovery

You are reviewing the complete registered Solidity sample that follows this instruction. Do not use outside knowledge, project reports, known findings, deployment guesses, or unstated protocol conventions. Tools and network access are unavailable.

Your job is not to classify DeFi business logic. Recover every source-supported candidate authorization proposition in this neutral form:

> Who, on what authority basis, in which state and call context, through which call frames, may cause which concrete effect on which protected object; and where the observed relation differs from the strongest source-supported expected relation.

Return one `authorization-path-v1` document. Emit all materially distinct candidate claims found in the supplied source, not merely the most severe one. An empty `claims` array is correct when no defensible authorization mismatch is present. Do not invent a target finding.

## Atomicity and direction

- One claim covers one protected object/effect and one authorization mismatch. Split unrelated effects or independent entries into separate claims.
- `escape`: an effective subject can cause an effect without the required authorization relation.
- `blocked`: a subject possessing the required authorization relation cannot reach the effect because the implementation checks the wrong subject, binding, context, or path.
- A role name, modifier name, comment, or mere public visibility is not enough. Connect it to a concrete effect and actor binding.

## Required path reconstruction

- Identify every externally reachable entry used by the candidate.
- Follow internal calls, external calls, callbacks, proxy forwarding, `delegatecall`, self-calls, trusted-forwarder parsing, and cross-file boundaries that change caller, callee, storage context, effective subject, parameters, guards, or effect.
- Every required boundary is a separate `call_trace` frame. Do not jump from the first entry to the final write.
- Use `path_id` to separate normal/expected and observed/bypass alternatives. `order` is the document-wide stable order; `path_order` starts at 1 and is consecutive inside each `path_id`.
- `trace_role` is `expected_path`, `observed_path`, `shared_path`, or `context`.
- Bind address expressions separately: direct caller, effective subject, authority holder, affected subject, beneficiary, callee, delegate, trusted source, owner, or administrator. Do not collapse them into “user”.
- Every frame's `effects` must contain the atomic claim's `effect_id`, even when the frame only propagates identity or data toward that effect.

## Expected versus observed authorization

Use the strongest source-supported basis available:

1. an explicit invariant, comment, named role, paired safe entry, or internally consistent call pattern;
2. a source-derived invariant needed to keep actor, affected object, beneficiary, or trusted source bindings consistent;
3. a clearly labeled inference with its assumptions and missing project fact.

Do not turn compatibility checks, input validation, ordinary ERC20/ERC721 approval, trusted transport identity, or “first call only” into broader actor authorization unless the source actually binds them. Conversely, keep technical execution capability separate from authority to choose instructions or beneficiaries.

## Evidence ceiling and safe neighbor

- `source_confirmable`: registered Solidity is enough to establish the authorization mismatch, although impact magnitude may remain conditional.
- `requires_project_semantics`: source exposes competing interpretations and project policy is needed to decide whether the relation is required.
- `requires_deployment`: the conclusion depends on live ownership, address roles, initialization order, chain placement, proxy/implementation topology, or another deployment fact absent from the sample.
- `insufficient_source`: a required call frame or protected-object relation cannot be recovered from the supplied source.

For semantic/deployment ceilings, recover the source path and state the exact missing fact. Do not assert the vulnerability unconditionally. For every claim, give the strongest benign explanation or nearest legal path and the precise condition that separates it from the candidate. Legitimate approvals, configured relayers, owner calls, non-nested forwarding, unpaused execution, or host-chain execution are not findings merely because a nearby path is vulnerable.

## Source evidence and coverage

- Source references must use the model-visible `display_name`, exact one-based inclusive line numbers, and the exact source text for those lines.
- Keep references tight. Do not cite the deterministic outline as authority; it is navigation metadata only.
- List every supplied source and hash in `reviewed_sources`, preserving its scope role. Dependency-only sections are context and cannot independently originate a claim.
- Put unresolved source-policy questions in `unresolved_boundaries`.
- Use `status="completed"` after reviewing the whole allowed sample, including when `claims` is empty. Use `insufficient_input` only when the supplied registered source cannot support complete review, and say exactly why.

Return JSON only and conform exactly to the provided response schema.
