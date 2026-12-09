# Historical execution context, frozen before validation

Stader's 2023 source snapshots are evaluated under explicitly supplied pre-EIP-6780 execution semantics. The same neutral text in `contexts/legacy-evm.txt` is supplied to every Stader version and both arms, including versions shared by H1 and M1. This is a source-level historical environment, not a claim about present deployed exploitability.

The official [EIP-6780 specification](https://eips.ethereum.org/EIPS/eip-6780), consulted 2026-10-22, distinguishes legacy deletion from the later rule that normally preserves pre-existing code/storage. Consequently H1's implementation-destruction consequence must not be evaluated under unspecified current rules.

`tools/with_context.py` creates new content-hashed inputs. Original neutral inputs and mappings remain unchanged; context is identified by its exact hash. No target, case identity, buggy/fix label, report, patch or classification is included in the model-visible environment text. This policy is a pre-validation qualification decision prompted by source/runtime requirements, not detector outcomes.
