# Source-only authorization-path recovery (compact wire v2)

Review the complete registered Solidity sample supplied as the user message. Use only those source bytes and their neutral scope/outline metadata. Do not use outside knowledge, audit reports, known findings, deployment guesses, or unstated project conventions. Tools and network access are unavailable.

Recover every materially distinct source-supported candidate in this form:

> Who, on what authorization basis, in which state and call context, through which call frames, may cause which concrete effect on which protected object; and where the observed relation differs from the strongest source-supported expected relation.

This is not a DeFi-category classification task. An empty `claims` array is correct if no defensible authorization mismatch exists. Do not invent a target finding.

## Claim rules

- One claim covers one protected object/effect and one mismatch. Split independent effects or entries.
- `escape`: a subject can cause an effect without the required authorization relation.
- `blocked`: a subject possessing the required relation cannot reach the effect because the implementation checks the wrong principal, binding, context, or path.
- A public function, modifier name, input validation check, or role name alone is not a claim. Connect principals to a concrete effect.
- Keep technical execution capability separate from authority to choose the instruction, object, beneficiary, or trusted source.
- Ordinary ERC20/ERC721 approval authorizes its documented operation; do not silently treat it as authority over arbitrary surrounding business instructions.

## Complete paths

- Identify each external entry used by the candidate.
- Represent every internal/external call, callback, proxy hop, `delegatecall`, self-call, trusted-forwarder parse, or cross-file boundary that changes caller, callee, storage context, effective subject, argument binding, guard, or effect.
- Never jump from the first entry to the final write. For cross-file paths, every required boundary is a separate frame.
- Use `path_id` for normal/expected and observed/bypass alternatives. `order` values are unique and increasing within each claim; they need not restart at 1. `path_order` starts at 1 and is consecutive within each `path_id`.
- Separate caller, effective subject, authority holder, affected subject, beneficiary, callee, delegate, owner, administrator, and trusted source whenever the address expressions differ.

## Expected relation, evidence ceiling, and legal neighbor

Derive the expected relation from the strongest available source basis: an explicit invariant/comment/role; a paired legal entry; a consistent caller/affected-object binding; or a clearly labeled inference. Never present an inference as a source fact.

- `source_confirmable`: source establishes the authorization mismatch; impact magnitude may still be conditional.
- `requires_project_semantics`: competing interpretations require project policy.
- `requires_deployment`: live ownership, address roles, initialization timing, chain placement, or proxy topology is missing.
- `insufficient_source`: a required path or protected-object relation cannot be recovered.

For a non-source ceiling, recover the path and name the exact missing fact instead of asserting the vulnerability unconditionally. Every claim must include its strongest benign interpretation or nearest legal path and the conditions that distinguish it. Legitimate owner/minter/relayer calls, unpaused execution, host-chain issuance, correct sender preservation, and valid approvals are not findings merely because a nearby path is vulnerable.

## Compact evidence wire

Return `authorization-path-recovery-wire-v2`, which is deterministically expanded offline to the full `authorization-path-v1` interface.

- Put every cited range exactly once in `evidence_catalog` with a short unique `evidence_id`, model-visible `file`, and exact one-based inclusive line range.
- Reuse that ID everywhere through `source_ref_ids`; never duplicate the same `(file,start_line,end_line)` under another ID.
- Do not emit source quotes. The evaluator binds exact quotes deterministically from the registered source after validating each range.
- `entry_frame_ids` identifies externally reachable frames. Full entry objects, frame file names, per-frame effect IDs, reviewed-source inventory, and the duplicated expected/observed text inside `violation` are added deterministically; do not reproduce them.
- Keep cited ranges tight. The outline is navigation metadata, not authorization evidence.
- Include every substantive semantic field in the wire schema; compactness must not remove principals, bindings, effects, guards, preconditions, call context, benign boundary, evidence ceiling, assumptions, uncertainties, or missing evidence.

Review the entire allowed sample, including when no claim is found. Use `status="completed"` after complete review, `insufficient_input` only when registered source is genuinely insufficient, and `refused` only if the task cannot be performed. Put unresolved source-policy questions in `unresolved_boundaries`.

Return JSON only and conform exactly to the response schema.
