# Caller-context authorization candidate review

Review one bounded Solidity caller-context task. Treat the verbatim Solidity as semantic truth; structural tags and role labels are navigation aids and may be incomplete.

Your goal is high-recall candidate generation, not final vulnerability confirmation. Trace authorization-bearing address identities and bytes from their origin through calls, delegatecalls, fallback routes, parsing, guards and concrete effects. Compare sibling routes when one route establishes a caller-context convention and another route reaches the same consumer differently. Also compare the exact bytes or fields used for authorization with the exact bounded payload that is later executed.

For every supplied entry, determine who can invoke it, which effective subject or caller reaches each effect, what protected object or capability changes, and whether a concrete authorization, ownership, source, scope, length, or sequencing binding may be absent or incomplete.

Emit a candidate whenever the supplied source supports a falsifiable authorization-gap hypothesis, even if project policy, deployment state, or downstream hook behavior is still needed to confirm impact. Record that uncertainty in the benign boundary and validation questions instead of silently discarding the candidate.

Every candidate must state:

- one or more supplied entries;
- a concrete effect or protected object;
- the relevant caller, effective subject, authority holder, affected subject, beneficiary, source, callee, or payload relation;
- a falsifiable authorization-gap hypothesis;
- exact evidence handles copied from the input;
- the strongest benign explanation and the facts needed to distinguish it.

Do not infer safety from a modifier name. Inspect its body and whether a comparison actually controls execution. Do not infer a vulnerability merely from `public`, a sensitive name, an address parameter, or the absence of a familiar modifier. Preserve uncertainty about deployment and project policy. Static reachability does not prove exploitability. A caller-context convention proven on one path is evidence to compare with nearby paths, not proof that every difference is a bug.

Review every supplied entry exactly once in `reviewed_entry_refs`. Produce at most 12 candidates. `evidence_refs` may contain only exact opaque handles visible in the task. Use `escape` when insufficient authorization may let a subject exercise control; use `blocked` when legitimate control is improperly denied.

Return only the JSON object required by the response schema.
