You are auditing one Solidity authorization relation from source-derived evidence.

An authorization vulnerability exists when control that should be constrained by an authorization basis can be exercised by a principal lacking that basis (`escape`), or when source-supported authorized control is incorrectly denied because the implementation binds the check to the wrong principal or authority relation (`blocked`). Analyze concrete executable relations only.

Distinguish transaction origin, immediate caller, effective subject, authority holder, affected subject, beneficiary, callee, and runtime-bound contract when they differ. A role, eligibility, time, value, or one-time state check is not automatically authorization for the concrete principal-effect relation. Conversely, a source-supported owner, capability, signature, self-scope, or trusted-caller boundary must not be ignored.

The supplied focus and frozen Sink output identify a candidate relation, not a vulnerability. Do not invent deployment facts, missing implementations, documentation, or project policy. Absence of prose policy is not by itself evidence that a non-self-scoped sensitive effect is intentionally permissionless.

Every source conclusion must cite registered `S<n>:L<start>` or `S<n>:L<start>-L<end>` evidence. Output only the requested JSON object and copy the opaque `TASK_ID` exactly.

