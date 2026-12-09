# MIMO M-06 fixed-commit context

Source version: `mimo-capital/2022-08-mimo` commit `093f46e870cf22d12c373db37e361bf27fc97661` (PR #1 mitigation-review head). All sources below were fetched read-only through the GitHub connector at this immutable commit. SHA-256 values describe the bytes saved in this directory.

| Saved path | Upstream path | SHA-256 | Read range |
|---|---|---|---|
| `MIMOProxy.sol` | `contracts/proxy/MIMOProxy.sol` | `3f95bac26cb5e5be533d8991ac44b31aaaec567a23046149528548a58bde3922` | all, lines 1–76 |
| `MIMOProxyGuard.sol` | `contracts/proxy/MIMOProxyGuard.sol` | `fce3d1e4c75b9fd4addf5911cf1e3c0865292a10667f933d0fd0eeacaadfe8df` | all, lines 1–78 |
| `interfaces/IMIMOProxyFactory.sol` | `contracts/proxy/interfaces/IMIMOProxyFactory.sol` | `5e15d3984be9abff497701f1020e946c2b15ee57000c5632c11486e2ba029df0` | all, lines 1–48 |
| `interfaces/IMIMOProxy.sol` | `contracts/proxy/interfaces/IMIMOProxy.sol` | `f0dbe18837c07448c1360e7fb9eb295e0039d0e24813ef7d50e3a3cb67587df8` | all, lines 1–15 |
| `interfaces/IMIMOProxyGuard.sol` | `contracts/proxy/interfaces/IMIMOProxyGuard.sol` | `799cd367880101be966f5e80777f87775a7cd79c754302a5a4787c268ce8631c` | all, lines 1–28 |
| `BoringBatchable.sol` | `contracts/libraries/BoringBatchable.sol` | `3fc16dc6098108b2385bb5536e81c3378a2523269b67be6d9a7bad47e83a1a7c` | all, lines 1–45 |

The factory source itself is the registered fixed file in `datasets/test_cases/mimo-m6/fixed/contracts/proxy/MIMOProxyFactory.sol`. The upstream sources establish that `execute` checks owner or the current guard's envoy permission before delegatecall; `setPermission` checks the current owner or proxy; `batch` delegatecalls only the same proxy with the original caller preserved. The external OpenZeppelin `Clones` implementation and `Errors.sol` definitions were not collected because their behavior is not material to the authorization conclusions here. This context does not establish any deployment address or runtime configuration.
