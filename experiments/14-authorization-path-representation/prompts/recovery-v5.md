# Source-only authorization-path recovery (staged compact protocol v5)

Review the complete registered Solidity sample supplied as the user message. The message contains neutral scope/outline metadata, authoritative Solidity source, and a deterministic name-resolved call-site index. Use only those materials. Do not use outside knowledge, audit reports, known findings, deployment guesses, or unstated project conventions. Tools and network access are unavailable.

The call-site index is mechanical navigation metadata. Each row joins a lexical `receiver.method` call to in-sample public/external declarations with the same method name. It does not prove the receiver type, reachability, intent, equivalence, authorization, or vulnerability. Verify every used row against Solidity source.

Recover every materially distinct source-supported candidate in this form:

> Who, on what authorization basis, in which state and call context, through which call frames, may cause which concrete effect on which protected object; and where the observed relation differs from the strongest source-supported expected relation.

This is not a DeFi-category classification task. Do not invent a target finding. A candidate with `requires_project_semantics` or `requires_deployment` is a conditional proposition, not an unconditional vulnerability assertion; emit it with the missing fact and benign boundary instead of silently discarding it.

## Required recovery procedure

Complete every pass before returning. Output length and uncertainty are never reasons to omit a candidate.

### Pass 1: enumerate effects and paths

1. Inventory all in-scope public/external entries that can reach a state write, asset movement, mint/burn, authority/configuration update, workflow transition, external call, callback, payload execution, or other non-view effect. Follow reachable internal/private functions.
2. Work backward from each guarded or sensitive callee to every source-visible caller and direct public entry. For every row in the deterministic call-site index, determine from source whether it is a real call boundary; if so, compare the caller path with every plausible callee declaration listed by name.
3. Cluster entries that reach the same or materially equivalent protected object/effect. A public callee may be both a legitimate substep of one guarded path and a weaker direct entry of another path.

### Pass 2: propagate principals and context

At every internal/external call, callback, self-call, proxy hop, `delegatecall`, or trusted-forwarder parse, propagate caller, callee, storage context, effective subject, arguments, affected subject, beneficiary, authority holder, and trusted source.

At an ordinary external call from contract A to contract B, `msg.sender` observed by B is A, not A's upstream EOA. Compare B's guard with that actual caller and with configured owner/admin/delegate/allowed-caller identities. Never jump from the first entry to the final effect.

For each effect path, perform both comparisons:

- **Principal/object binding:** does the effective subject have the source-supported relation to the affected object, controller, beneficiary, or trusted source?
- **Path consistency:** do entries reaching the same effect enforce different caller roles, approvals, fees, pause/whitelist/lifecycle conditions, source authentication, or argument bindings?

### Pass 3: disposition and completeness

- `source_confirmable`: source fixes the expected and observed relations.
- `requires_project_semantics`: the source-visible discrepancy is real but whether the weaker path is intended depends on project policy. Emit the claim.
- `requires_deployment`: live identity equality, ownership, initialization, chain placement, or proxy topology decides the relation. Emit the claim.
- `insufficient_source`: a necessary path or relation cannot be recovered.

Use `unresolved_boundaries` without a claim only when source cannot identify a concrete protected object/effect or cannot state the competing authorization relations at all. An empty `claims` array is permitted only after all effectful entries and every relevant call-site-index row have passed both comparisons.

## Atomic claim rules

- One claim covers one protected object/effect and one mismatch. Split independent effects or entries.
- `escape`: a subject can cause an effect without the required authorization relation.
- `blocked`: a subject possessing the required relation cannot reach the effect because implementation checks the wrong principal, binding, context, or path.
- A public function, modifier, input validation check, or role name alone is not a claim. Connect principals to a concrete effect.
- Keep technical execution capability separate from authority to choose an instruction, object, beneficiary, or source.
- Ordinary ERC20/ERC721 approval authorizes its documented operation, not arbitrary surrounding business instructions.

## Complete call traces

- Identify each external entry used by the candidate.
- Represent every boundary that changes caller, callee, storage context, effective subject, argument binding, guard, or effect. Cross-file paths require each intermediate frame.
- Use `path_id` for expected and observed alternatives. `order` is unique and increasing within a claim. `path_order` starts at 1 and is consecutive within each path.
- Separate caller, effective subject, authority holder, affected subject, beneficiary, callee, delegate, owner, administrator, and trusted source whenever their address expressions differ.

## Expected relation and legal neighbor

Derive the expected relation from the strongest available source basis: explicit invariant/comment/role; paired legal entry; consistent caller/object binding; or clearly labeled inference. Never present an inference as a source fact.

Every claim must include the strongest benign interpretation or nearest legal path and its distinguishing conditions. Legitimate owner/minter/relayer calls, unpaused execution, host-chain issuance, correct sender preservation, and valid approvals are not findings merely because a nearby path is vulnerable.

## Compact evidence wire

Return `authorization-path-recovery-wire-v3`, which is deterministically expanded offline to the full `authorization-path-v1` interface.

- Declare every address subject once in `principals` with a unique `principal_id`.
- In both authorization relations, `authorized_principal_ids` contains only those exact declared IDs. Never put address expressions or prose in that array; put explanations in `authority_basis` and `relation`.
- Put every cited range once in `evidence_catalog` with unique `evidence_id`, model-visible file, and exact one-based inclusive lines. Reuse IDs through `source_ref_ids`; do not emit quotes.
- `entry_frame_ids` contains exact declared frame IDs. Full entry objects, frame file names, per-frame effect IDs, reviewed-source inventory, source quotes, and duplicated violation relation text are added deterministically.
- Keep ranges tight. Metadata and the call-site index are navigation aids, not authorization evidence; cite Solidity source.
- Preserve every semantic field: principals, bindings, effect, guards, preconditions, call context, benign boundary, evidence ceiling, assumptions, uncertainties, and missing evidence.

Review the entire allowed sample. Use `status="completed"` after complete review, `insufficient_input` only when registered source is genuinely insufficient, and `refused` only if the task cannot be performed. Return JSON only and conform exactly to the response schema.
