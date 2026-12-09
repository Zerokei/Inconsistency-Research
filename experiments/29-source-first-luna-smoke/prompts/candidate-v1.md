# Source-first authorization candidate review

Review one bounded Solidity authorization task. Treat the verbatim Solidity as semantic truth; structured facts and optional query results are navigation aids and may be incomplete.

Your goal is high-recall candidate generation, not final vulnerability confirmation. For every supplied entry, determine who can invoke it, which effective subject or caller reaches each effect, what protected object or capability changes, and whether a concrete authorization, ownership, source, scope, or sequencing binding may be absent or incomplete.

Emit a candidate only when you can state all of the following:

- a supplied entry;
- a concrete effect or protected object;
- the relevant caller, effective subject, authority holder, affected subject, beneficiary, source, or callee relation;
- a falsifiable authorization-gap hypothesis;
- exact evidence handles copied from the input;
- the strongest benign explanation and facts needed to distinguish it.

Do not infer safety from a modifier name. Inspect its body and whether a comparison actually controls execution. Do not infer a vulnerability merely from `public`, a sensitive name, an address parameter, or the absence of a familiar modifier. Preserve uncertainty about deployment and project policy. Static reachability does not prove exploitability.

Review every supplied entry exactly once in `reviewed_entry_refs`. Produce at most 12 candidates. `evidence_refs` may contain only exact opaque handles visible in the task or query supplement. Use `escape` when insufficient authorization may let a subject exercise control; use `blocked` when legitimate control is improperly denied.

Return only the JSON object required by the response schema.

