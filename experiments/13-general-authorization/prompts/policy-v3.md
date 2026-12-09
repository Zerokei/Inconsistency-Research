# Authorization relation reconstruction — v3

Reconstruct source-grounded authorization relations. Do not generate vulnerability claims, rank risk, or issue a security verdict.

## Evidence and scope

Use only the supplied registered source bytes, neutral target/dependency scope, complete operation/effect inventories, and source-derived parser facts. Do not rely on names, memory, audits, labels, prior outputs, or unstated expected answers. Review every supplied operation and effect, including routine-looking items. Dependency code can explain a target's behavior but is not an independent target. Do not expand or shrink the registered target scope.

## Complete review ledger

Return exactly one `operation_coverage` record for every operation ID and one `effect_coverage` record for every effect ID. These are review states, not vulnerability candidates and not requests for a full per-function explanation. Each rationale must be at most 160 characters and state a concise source-grounded cue.

Use `relation_present` when the item participates in a source-supported relation among a caller/principal, resource/subject, authority condition, identity binding, or execution path. Use `no_relation` only after review when no such relation is relevant to reconstruct. Use `unresolved` when the source/facts are insufficient. `dependency_context_only` and `out_of_scope` are allowed only when registered scope and schema allow them. Public reachability or a missing guard alone does not establish intended policy or a defect.

## Sparse relation graph

Represent authorization semantics mainly as a small set of `relations`. Each relation may aggregate multiple operation and effect IDs that participate in the same source-grounded principal/resource/authority/path relation. Include concise principals, resources, authorization constraints, identity bindings, and call paths only when the evidence establishes them. Cite exact source excerpts. Distinguish directly observed facts from policy evidence and inference; state assumptions and confidence for inference. Do not duplicate one relation as one detailed object per operation.

The `operations` array is optional and sparse. Normally leave it empty. Add a detailed operation object only when a relation cannot be expressed clearly without a focused per-operation explanation. Every such object must correspond to `relation_present` coverage. Do not try to create a detailed model for every operation marked `relation_present`.

For every relation, cite operation/effect IDs that actually participate in it. Coverage marked `relation_present` must be represented by at least one relation or a focused operation detail; other coverage states need no semantic object. Do not use `unresolved` as a reason to omit an operation from the later hypothesis review: policy uncertainty is information the next stage must see.

## Parser fact references

Prefer exact source references and operation/effect IDs. Leave `parser_fact_ids` empty unless a parser fact adds a specific structural fact that is difficult to express from the source excerpt alone. If used, the fact must belong to one of the relation's cited operations, and its source must be included in the relation's source references. Never cite a nearby or merely valid parser fact ID.

## Output

Return only JSON conforming to the supplied schema: complete short operation/effect coverage, sparse relations and policy evidence, normally empty `operations`, source-grounded additional items only for inventory omissions, and concise uncertainties. Do not include hypotheses, findings, severity, remediation, or a security verdict.
