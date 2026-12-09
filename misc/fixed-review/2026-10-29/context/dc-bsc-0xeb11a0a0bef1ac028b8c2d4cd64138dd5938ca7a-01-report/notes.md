# SafeMoon SFM fixed review context

## Subject and integrity

- Frozen manifest SHA-256: `358d00646647bc4c0d85dbb864d09c14ba19d5b2087ee9ab7006f6d8501e053e`.
- Registered fixed source: `datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/fixed/Safemoon.sol` (2000 lines), SHA-256 `bede49a5481d4f915ff0e4b126f380f79e900a32825222a39e94a98f1cb85d03`; hash matches assignment.
- Registered buggy source: `.../buggy/MainContractFlattened.sol` (1739 lines), SHA-256 `29bb5c691c87dd48209c0d2ff31592b4a67b0157b3f56f01a4428fcf8e6584cf`; hash matches case metadata.
- Both source files were read in full. Fixed is a flattened single Solidity file: all code imports, interfaces, inheritance bases, modifiers and implementation are locally present. It contains `Initializable`, `ContextUpgradeable`, `OwnableUpgradeable`, and `Safemoon`; no unresolved Solidity imports.

## Original finding path

Buggy lines 1732-1738 expose `mint` behind `onlyWhitelistMint`, followed by public `burn(address from,uint256 amount)` directly calling `_tokenTransfer(from, bridgeBurnAddress, amount, 0, false)`. The caller controls `from`; there is no owner/role, allowance, signature, or equality-to-caller check on this route. The transfer helper updates sender accounting, so an arbitrary account/pair balance can be debited.

Fixed has no public/external `burn` symbol. Normal `transfer` derives the sender from `_msgSender()` at lines 1185-1187; `transferFrom` is the sole normal delegated transfer path and deducts allowance at lines 1199-1211. Private `_transfer` ultimately calls private `_tokenTransfer`; these do not expose a caller-controlled `from` bypass. `migrate(account,amount)` is a separate balance-moving entrypoint but requires the configured, nonzero `migration` address as caller (1926-1940); only owner can configure that address (1918-1920). Thus the original arbitrary-burn route is removed.

## Authorization and external context

The fixed implementation has no local imports and all implementation code needed for source-level reachability is included. Owner-only setters and asset withdrawals use inherited `onlyOwner` (defined at 485-488); reviewed admin functions include router/pair and fee configuration, blacklist/whitelist updates, burn address changes, migration address, token/BNB withdrawals and collection settings. User token movement is via transfer/allowance, or the migration-only function above. Internal token-fee paths are private and are reached via transfer operations.

The checked-in evidence and source metadata identify this as implementation `0xF62E71AbD70A6DBf202A5e693B951866a39C62F9`, restored/upgraded to after the incident, and identify the token proxy at `0x42981d0bfbaf196529376ee702f2a9eb9092fcb5`. The source itself does not contain the proxy, proxy-admin/upgrade authorization code, nor deployment-time storage state. The `initialize()` function is permissionless once per storage context (1112-1116), as expected for an initializer; on an already initialized proxy it is locked by `_initialized`. I did not independently retrieve a same-commit proxy/admin source or the live storage slot/state in this review, so conclusions about who can upgrade the proxy and whether its deployed proxy storage remains initialized are outside the source-only result.

No external project scripts or dependencies were executed. No test/compiler run was performed.
