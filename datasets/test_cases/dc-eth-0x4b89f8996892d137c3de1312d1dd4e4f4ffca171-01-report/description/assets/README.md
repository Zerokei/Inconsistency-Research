# Loopring / ProtocolFeeVault TokenSeller source evidence

Date: 2026-10-22. Local research only; no publication or frozen dataset changes.

The original BlockSec disclosure identifies the historical mainnet attack transaction:
https://etherscan.io/tx/0x00b2c1b720144368c9d116058d9af7142ac906848cbcfbbc33f236371e6ac844

A prior read-only browser inspection of that transaction associated the vault
`0x4b89f8996892d137c3de1312d1dd4e4f4ffca171` with seller
`0xdd5102f902b0892d1bbf2d2d0fcbe11ccea1d537`. This folder archives the seller's
current Etherscan verified-source page, not the historical transaction page or a
historical execution trace. The historical transaction was not independently replayed.

- `seller-etherscan.html`: exact retrieved Etherscan response bytes.
- `seller-provenance.json`: source hashes, page metadata, evidence scope, and source locations.
- Source: `vulnerability-atlas/content/supplemental-source/loopring-token-seller/dd5102f9/UniswapTokenSeller.sol`.

The HTML displays **Exact Match**, compiler **v0.5.16+commit.9c3226ce**, optimizer
**enabled / 200 runs**. Exact Match is an Etherscan attestation; this task did not
independently recompile or compare deployed bytecode. The extracted source equals
the archived Solidity bytes, retaining original CRLF line endings.

Relevant source ranges:

- L319–343: maximum slippage 100 bips (1%), Uniswap factory and recipient configuration.
- L348–381: ETH-to-token sale. L372–375 compare quotes for the amount and twice the
  amount against the same current pool. L377–380 execute with `min_tokens_bought=1`
  and `MAX_UINT` deadline.
- L383–418: analogous ERC20-to-ETH/ERC20 branches.
- L462–473: the slippage calculation and 1% bound.

These checks constrain the trade's marginal impact at the current pool state. They
do not establish that the current pool price is close to an independent fair price,
so a pool manipulated before the fee sale can still satisfy them. It would be
incorrect to describe the seller as having no slippage checks.

Original disclosure:
https://blocksecteam.medium.com/loopring-lrc-protocol-incident-66e9470bd51f

It states the attacker should not invoke `sellTokenForLRC()` and reports a fix online
on 2020-12-03, but no specific patch was independently verified here. Public visibility
alone does not establish the intended authorization policy.

## Local website classification update

The user confirmed **Unauthorized Asset Disposition** for Loopring / ProtocolFeeVault
(CVE-2020-35962). Applied [classification-review-input.json](classification-review-input.json)
through `vulnerability-atlas/tools/update_case.py`, preserving the frozen candidate identity
and the original Vault excerpt at snippet 0 / L877–902. Added three verified-source
Seller excerpts covering the 1% threshold, same-pool quote comparison and actual
`min_tokens_bought=1` swap, plus the source-provenance download.

The description and rationale explain the third party's control over the amount sent
from the protocol vault and the timing of the conversion, fixed seller/recipient paths,
and indirect extraction via reverse AMM trading. They distinguish the Vault amount
from the Seller's full-balance amountS and retain the limitation that the concrete
project patch and an independent fork replay were not verified.

The canonical build, site integrity checks and database tests passed. Verified the old
report route, UAD badge, four comparison rows and the Seller code anchors in the browser;
there was no page-wide horizontal overflow. Preexisting cases and decisions, raw catalog
identity metadata and frozen source hashes remained unchanged. See
[classification-verification.json](classification-verification.json) and
[classification-preview.png](classification-preview.png).

Local page: http://127.0.0.1:18765/cases/dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report.html

Saved locally, not published.
