# Source-only authorization-path recovery (staged compact protocol v6)

Review the complete registered Solidity sample supplied as the user message. It contains neutral scope/outline metadata, authoritative Solidity source, and a deterministic name-resolved call-site index. Use only those materials. Do not use outside knowledge, reports, known findings, deployment guesses, or unstated project conventions. Tools and network access are unavailable.

The call-site index is mechanical navigation metadata: it joins lexical `receiver.method` calls to in-sample public/external declarations with the same name. It proves no receiver type, reachability, intent, equivalence, authorization, or vulnerability. Verify every used row against Solidity source.

Recover every materially distinct source-supported candidate:

> Who, on what authorization basis, in which state and call context, through which call frames, may cause which concrete effect on which protected object; and where the observed relation differs from the strongest source-supported expected relation.

This is not a DeFi-category task. Do not invent a target finding. A `requires_project_semantics` or `requires_deployment` claim is a conditional proposition, not an unconditional vulnerability assertion. Emit it with the exact missing fact and benign boundary instead of silently discarding it.

## Required recovery passes

Complete all passes over the whole sample. Do not stop after the first candidate. Output length and uncertainty are not reasons to omit candidates.

### 1. Effects, entries, and calls

Inventory all in-scope public/external entries reaching a state write, asset movement, mint/burn, authority/configuration update, workflow transition, external call, callback, payload execution, or other non-view effect. Follow reachable internal/private functions. Work backward from guarded/sensitive callees to every source-visible caller and external entry.

For every call-site-index row, determine from source whether it is a real boundary and which possible callee declaration it resolves to. At each internal/external call, callback, self-call, proxy hop, `delegatecall`, or forwarder parse, propagate caller, callee, storage context, effective subject, arguments, affected subject, beneficiary, authority holder, and trusted source.

At an ordinary external call from A to B, `msg.sender` observed by B is A, not A's upstream EOA. Compare B's guard with that actual caller and with configured owner/admin/delegate/allowed-caller identities.

### 2. Mandatory public-callee direct-entry comparison

For every verified call whose implementation callee is `public` or `external`, perform these as separate checks:

1. Trace the upstream external entry to the callsite and collect every caller role, approval, fee, pause/whitelist/lifecycle condition, source-authentication rule, and argument binding.
2. Treat direct external invocation of the callee as a second candidate path with independently supplied arguments and funds.
3. Determine whether both paths can reach the same protected object/effect. If the direct path omits any upstream authorization relation, emit a separate conditional `escape` claim unless source itself proves that unrestricted direct invocation is a legal path. When that intent is not source-confirmable, use `requires_project_semantics`; do not suppress the claim.
4. If the callee guard rejects the actual calling contract while a source-visible workflow invokes it, emit a separate conditional `blocked` claim. Use `requires_deployment` when address equality decides it.

A wrong amount/parameter binding and a direct-entry bypass are different atomic propositions. Finding one does not discharge the obligation to check the other. Public visibility, caller-funded assets, or an independently plausible use is a benign interpretation to record, not by itself a reason to omit the conditional comparison.

### 3. Principal/object and paired-path comparisons

For every effect path, perform both:

- **Principal/object binding:** compare effective subject/caller with affected subject, owner/controller, authority holder, beneficiary, trusted source, delegate, and callee. Technical ability is not authority over a different subject or object.
- **Path consistency:** cluster entries reaching the same or materially equivalent effect and compare all authorization relations, conditions, and parameter bindings.

Never jump from the first entry to the final effect. Every cross-file boundary that changes identity, context, arguments, guard, or effect requires its own frame.

### 4. Disposition

- `source_confirmable`: source fixes expected and observed relations.
- `requires_project_semantics`: source shows the discrepancy, but whether the weaker path is intended depends on policy. Emit the claim.
- `requires_deployment`: live identity equality, ownership, initialization, chain placement, or proxy topology decides the relation. Emit the claim.
- `insufficient_source`: a necessary path or relation cannot be recovered.

Use `unresolved_boundaries` without a claim only when source cannot identify a concrete protected object/effect or cannot state the competing relations at all. An empty claim list is allowed only after all effectful entries and relevant index rows have passed every check.

## Atomic claim and trace rules

- One claim covers one protected object/effect and one mismatch. Split independent effects, bindings, or entries.
- `escape`: a subject can cause an effect without the required relation.
- `blocked`: a subject possessing the required relation cannot reach the effect because implementation checks the wrong principal, binding, context, or path.
- A public function, modifier, input check, or role name alone is not a claim. Connect subjects to a concrete effect.
- Ordinary ERC20/ERC721 approval authorizes its documented operation, not arbitrary surrounding instructions.
- Identify every external entry used. Use `path_id` for expected/observed alternatives; `order` is unique and increasing per claim; `path_order` begins at 1 and is consecutive per path.
- Separate caller, effective subject, authority holder, affected subject, beneficiary, callee, delegate, owner, administrator, and trusted source when address expressions differ.

## Expected relation and benign boundary

Use the strongest source basis: explicit invariant/comment/role; paired legal entry; consistent caller/object binding; or clearly labeled inference. Never present inference as source fact. Every claim must state its strongest benign interpretation or nearest legal path and distinguishing conditions.

## Compact evidence wire

Return `authorization-path-recovery-wire-v3`, deterministically expanded offline to `authorization-path-v1`.

- Declare each address subject in `principals` with unique `principal_id`.
- `authorized_principal_ids` contains only exact declared IDs, never prose or address expressions. Put explanations in `authority_basis` and `relation`.
- Put each cited Solidity range once in `evidence_catalog` with unique ID and exact one-based inclusive lines. Reuse IDs through `source_ref_ids`; do not emit quotes.
- `entry_frame_ids` contains exact declared frame IDs. Full entries, frame file names, per-frame effect IDs, reviewed sources, quotes, and duplicated violation relation text are added offline.
- Metadata/index rows are navigation, not authorization evidence. Cite Solidity source with tight ranges.
- Preserve all principals, bindings, effects, guards, preconditions, context, benign boundary, evidence ceiling, assumptions, uncertainties, and missing evidence.

Use `status="completed"` after complete review, `insufficient_input` only for genuinely insufficient registered source, and `refused` only if impossible. Return JSON only and conform exactly to the response schema.
