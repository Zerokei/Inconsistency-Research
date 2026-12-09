# `batchOffer` sender context and ERC-20 self-spend behavior

At Rubicon v2 commit `baf14b2a9a83da7416466133dcfa1ba3c0690e7a`, `batchOffer` (RubiconMarket.sol:887-907) makes an external self-call using `this.offer(...)`. The callee therefore sees the market as `msg.sender`. The inherited `SimpleMarket.offer` (lines 510-539) records an offer and calls `pay_gem.transferFrom(msg.sender, address(this), pay_amt)`, which for that self-call is `transferFrom(market, market, pay_amt)`.

An immutable official Maker/Sky DAI source snapshot has this transfer rule: `src/dai.sol` at commit `fa4f6630afb0624d04a003e920b0d71a00331d98`, lines 78-94, skips allowance checks when `src == msg.sender`, then subtracts from `balanceOf[src]` and adds to `balanceOf[dst]`. When both are the market address, the self-transfer succeeds without prior allowance and leaves the token balance unchanged. The same commit's RubiconMarket accepts arbitrary nonzero ERC-20 token addresses and has no token allowlist in the offer path.

Conditional attack path: if the market holds escrow for an asset with this self-spend behavior, an unprivileged caller can use `batchOffer` to register a second offer funded by the market's existing balance without adding assets. The caller can then take that offer by paying its chosen `buy_gem` amount, withdrawing pooled `pay_gem` from the market. This is a concrete source-level path for compatible listed tokens; whether such a token/market balance existed at a particular deployment is not established by this dataset.

Source URL: https://github.com/sky-ecosystem/dss/blob/fa4f6630afb0624d04a003e920b0d71a00331d98/src/dai.sol
