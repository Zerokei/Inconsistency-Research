# PoolTogether source-snapshot evidence

Source URLs and immutable refs are indexed in [`source-snapshot.json`](./source-snapshot.json). The notes below preserve the exact scope language needed to distinguish the July audit, the mitigation review and the separately audited Draw Auction caller.

## July 2023 audit: what was in scope

The official [July audit README](https://github.com/code-423n4/2023-07-pooltogether/blob/main/README.md) pins the audited submodules. Its Out-of-Scope section says:

> “The contracts are not complete, but you can assume the auction will be a singleton contract on each chain.”

The same paragraph assigns the assumed Draw Auction the privileged ability to withdraw PrizePool reserve. The README's scope table pins `pt-v5-prize-pool` at `4bc8a12b857856828c018510b5500d722b79ca3a`, `pt-v5-vault` at `b1deb5d494c25f885c34c83f014c8a855c5e2749`, `pt-v5-claimer` at `57a381aef690a27c9198f4340747155a71cae753`, and `pt-v5-twab-controller` at `0145eeac23301ee5338c659422dd6d69234f5d50`.

## August 2023 mitigation review: M-06 repair

The [official mitigation review](https://code4rena.com/audits/2023-08-pooltogether-mitigation-review) ran August 21–29 and includes M-06. Its Individual PRs table maps:

> “PRIZE-PR-31 | M-06 | Record deployer and permission draw manager”

The same page identifies the reviewed project branches as `pt-v5-prize-pool`, `pt-v5-twab-controller`, `pt-v5-vault` and `pt-v5-claimer`, and states that the PRs had been merged into `main`. It does not list `pt-v5-draw-auction` among those mitigation-review branches.

The [official PrizePool PR #31](https://github.com/GenerationSoftware/pt-v5-prize-pool/pull/31) merged as `06d2eee7c7530a12629ef7eb44bf392ae2713343`. The [Aug 21 20:00 UTC cutoff PrizePool tree](https://github.com/GenerationSoftware/pt-v5-prize-pool/tree/ab5460d38e2bdb40034223c0cda651ea873fcd59) descends from that fix merge and from the July audit commit.

## Draw Auction: separately audited caller source

The [August Part Deux audit README](https://github.com/code-423n4/2023-08-pooltogether/blob/main/README.md) includes Draw Auction in its separate scope and pins its submodule to `f1c6d14a1772d6609de1870f8713fb79977d51c1`. The [exact Aug 21 cutoff tree](https://github.com/GenerationSoftware/pt-v5-draw-auction/tree/9f2579b88d12a90f7bb021f63000ef5f536239a4) contains commit `3041c7a5ec5c86c794fc7e6ba85d1400c13679ce` (Aug 18), which adds `onlyRngAuctionRelayer` to `RngRelayAuction` and a test rejecting unauthorized relayers; its merge `f9ef8937efa1082c55534366a83e209e6318a495` is also an ancestor. This is caller context from the separate Part Deux audit and a different repository, not part of the M-06 mitigation review branch list.
