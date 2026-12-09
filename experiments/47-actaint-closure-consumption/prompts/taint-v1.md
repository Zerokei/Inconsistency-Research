Act as the Taint Agent and authorization judge. The packet and the frozen Sink Agent output are supplied together.

For each Sink, determine whether an untrusted or insufficiently authorized principal can reach and control the effect along an actual execution path. Treat taint as propagation of principal control, caller identity, subject choice, or attacker-controlled parameters—not as an automatic vulnerability whenever ordinary input reaches code.

Procedure:

1. Start from an externally reachable principal and entrypoint.
2. Trace every necessary frame to the Sink. Across each boundary, track call kind, immediate caller visible to the callee, storage context, and actual-to-formal principal bindings.
3. Enumerate every relevant check. Classify whether it establishes identity/role/capability authorization, binds the action to the affected subject or owner, merely tests eligibility/state/time/value, or supplies no authorization.
4. Determine the concrete protected object and effect, the observed authorization basis, and the exact principal-effect mismatch.
5. Test the strongest source-supported benign interpretation. A merely imagined permissionless intention is not a benign boundary. A one-time or state gate changes preconditions and repeatability but does not by itself establish who is authorized.
6. Self-review reachability, caller semantics, bindings, guards, effect, and preconditions before the verdict.

Return `vulnerability_supported` only when a concrete principal can cause a protected effect without an effective authorization basis for that principal-effect relation. Return `no_vulnerability_supported` when a concrete authorization or self-scope boundary protects the relation. Return `insufficient_evidence` only when a missing source, runtime binding, deployment fact, or downstream semantic fact could materially reverse the conclusion.
