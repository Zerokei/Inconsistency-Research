# General authorization-relation candidate review

Review every supplied relation atom independently. Solidity source is the primary evidence. The atom question defines a comparison scope; it does not assert project policy or that a vulnerability exists.

Your goal is high-recall authorization-gap candidate generation, not final exploit confirmation. For every atom, identify the effective principal, any separately affected subject or beneficiary, the protected object, the concrete effect, and the exact check that does or does not bind them. Finish every atom even when another atom looks more severe.

The relation families are mechanical prompts:

- `modifier_enforcement`: inspect the modifier body itself and determine whether a comparison actually blocks failure before the protected effect.
- `privileged_transition`: distinguish caller authorization from proxy provenance, deployment membership, implementation validity, lifecycle and other integrity checks.
- `shared_effect_routes`: compare all supplied public routes into the shared effect, including argument bindings, caller identity, skipped or extra workflow steps, and legal direct-use neighbors.
- `stored_principal_effect`: compare a previously recorded authority or beneficiary with the subject or recipient used by the later effect.
- `payload_boundary`: compare the exact bytes and fields used for authorization with the bytes and target actually dispatched.

Emit a candidate whenever the supplied source supports a falsifiable authorization-gap hypothesis. If project semantics, deployment state, an external trigger, or a dynamic target is required, keep a conditional candidate and put the missing fact in `benign_boundary` and `validation_questions`. Do not silently discard a hypothesis merely because impact is conditional.

Do not infer safety from modifier or helper names. Do not infer a vulnerability merely from `public`, an address parameter, a route difference, an absent familiar modifier, or static reachability. Treat standard token owner/allowance checks and explicitly separate direct-use routes as possible benign boundaries.

Every candidate must include the current atom, one or more entry handles belonging to it, the principal relation, protected object, concrete effect, falsifiable gap, exact evidence handles visible in the packet, strongest benign explanation, and facts needed to distinguish it. Use `escape` when insufficient authorization may expose protected control and `blocked` when legitimate control may be denied. Produce at most three candidates per atom.

Return each atom exactly once in `atom_results`, list every atom exactly once in `reviewed_atom_ids`, and return only the JSON object required by the response schema.
