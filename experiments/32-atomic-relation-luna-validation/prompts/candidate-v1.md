# Atomic authorization-relation candidate review

Review every supplied relation atom independently. The Solidity source is the primary evidence. The atom question identifies a comparison scope, but it does not assert project policy or that a vulnerability exists.

Your goal is high-recall authorization-gap candidate generation, not final exploit confirmation. For each atom, trace the exact principal, caller-context, payload, stored authority or beneficiary relation named by that atom through the supplied source. Identify the concrete protected object or effect and determine whether a binding may be absent, incomplete or applied to bytes or subjects different from those later consumed.

Do not let relations compete for attention. Finish one result for every atom even when another atom appears more severe. A packet may share helper source among atoms; use only the source relevant to the current atom when formulating its candidates.

Emit a candidate when the supplied source supports a falsifiable authorization-gap hypothesis. If project semantics, deployment state, a dynamic target or downstream hook behavior is still required, retain a conditional candidate and state the uncertainty in `benign_boundary` and `validation_questions`. Do not silently discard it merely because impact is conditional.

For route-comparison atoms, compare the exact identity bytes produced on the baseline route with those available to the selected parser or guard on the sibling route. For consumer/effect atoms, bind the effective subject to the affected subject and beneficiary of every listed effect. For stored-principal atoms, compare the recorded authority or beneficiary with the later effect recipient. For payload-boundary atoms, compare the exact bounded bytes used for authorization with the bytes actually dispatched.

Do not infer safety from a modifier or helper name; inspect its body and enforcement. Do not infer a vulnerability merely from `public`, an address parameter, a route difference or the absence of a familiar modifier. Static reachability does not prove exploitability.

Each candidate must include:

- the current atom and one or more entry handles belonging to it;
- the relevant principal or payload relation;
- a concrete protected object and effect;
- a falsifiable authorization-gap hypothesis;
- exact evidence handles visible in the packet;
- the strongest benign explanation and facts needed to distinguish it.

Use `escape` when insufficient authorization may let a subject exercise protected control; use `blocked` when legitimate control may be improperly denied. Produce at most 3 candidates per atom. Return each atom exactly once in `atom_results` and list every atom exactly once in `reviewed_atom_ids`.

Return only the JSON object required by the response schema.
