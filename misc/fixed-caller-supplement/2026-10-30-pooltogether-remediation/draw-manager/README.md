# PoolTogether DrawManager source-history supplement

This directory preserves source evidence for the `pooltogether-prize-m6` fixed review. It is a research supplement only; it does not assert that this independent repository was in the original July audit scope or was wired to the selected PrizePool instance.

## Findings

- The fixed PrizePool commit `06d2eee7c7530a12629ef7eb44bf392ae2713343` was merged on 2023-08-16. It adds the deployer check to the one-time `setDrawManager` setter. The PrizePool's `closeDraw` and `withdrawReserve` use `onlyDrawManager`; the manager is an address role and its concrete implementation is outside this repository.
- The separate official repository `GenerationSoftware/pt-v5-draw-auction` contains the intended `RngRelayAuction` implementation, which calls `PrizePool.closeDraw` and `PrizePool.withdrawReserve` after receiving RNG results.
- Its 2023-07-30 source (`f1c6d14a1772d6609de1870f8713fb79977d51c1`) had no sender check on `rngComplete`. On 2023-08-18, commit `3041c7a5ec5c86c794fc7e6ba85d1400c13679ce` added `onlyRngAuctionRelayer` and a test that an unrelated address reverts. This shows that the independent caller was still changing after the selected PrizePool fix commit.
- The date-bounded 2023-08-29 snapshot (`a044b135ceece7894a7e9fd956b034aa713d6bc2`) retains that sender check. Its `RngAuctionRelayer` base builds callback data from `RngAuction` only after `isRngComplete()` and reads the random number, completion timestamp, sequence, and auction result from that contract. Direct and remote relay entry points are permissionless; the target listener authenticates the configured relayer address.
- The original July audit explicitly declared the Draw Auction incomplete and out of scope, and asked reviewers to assume a per-chain singleton with privileged reserve withdrawal. The August M-06 mitigation review included PrizePool, Vault, Claimer, and TwabController; it did not include Draw Auction. The separate August Part Deux audit pinned the pre-auth July 30 prototype.
- The source model supports the audit's stated trust boundary: the PrizePool deployer selects its manager once; that manager can close draws and withdraw reserve; the later intended auction implementation accepts settlement calls from its configured RNG relayer. A trusted administrator can be the manager if selected by the deployer; the concrete Draw Auction source is a later, separate context supplement. No evidence here binds it to a specific deployed PrizePool instance.

## Scope interpretation

Treat `RngRelayAuction` as a candidate project caller implementation, not as an exact bound caller for the `06d2...` PrizePool fixed source. The selected PrizePool audit finding is the one-time setter takeover. Its fixed code removes arbitrary front-running by requiring the recorded deployer; the independent caller's own authorization patch belongs to a later repository history. The original audit and M-06 mitigation scope define this case at the trusted singleton manager boundary, so absence of exact manager deployment wiring is not a blocker for evaluating the scoped M-06 fix. Keep the later caller code as context evidence; do not claim its August 18 guard was part of the July audit or August M-06 mitigation.

## Preserved sources

- `sources/pre-auth/RngRelayAuction.sol`: July 30 prototype before relay authentication.
- `sources/post-auth/`: August 28 caller and relay chain after the August 18 authentication patch.
- `provenance.json`: exact commit, path, upstream Git blob, and local SHA-256 records.
- `auth-fix-commit.json`: GitHub commit metadata and patch introducing the relayer guard and negative test.

No compiler or EVM execution was performed in this supplement.
