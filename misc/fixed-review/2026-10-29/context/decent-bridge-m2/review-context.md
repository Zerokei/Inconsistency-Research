# decent-bridge-m2 review context

## Fixed router provenance

The registered fixed source is `decentxyz/decent-bridge` commit `092ad9dd72356f1e42cfbc04dbec295e7f8f003a`, path `src/DecentEthRouter.sol`, matching the local fixed SHA-256 `b1599cc4c3d254fb34aef1e6076da4e7388a6d0945f6feff9d0a83fa74740776`. The immutable commit tree contains the router and its interfaces, but no `DecentBridgeAdapter.sol` or UTB source. A GitHub contents lookup for `src/DecentBridgeAdapter.sol` at this commit returned 404.

## Official router-repository setup evidence

The fixed commit's `Readme.md` documents `deploy-decent-bridge` and `wire-up` tasks for deploying and wiring the core bridge. The saved `test/common/DecentBridgeDeploymentSetup.sol` deploys `DecentBridgeExecutor`, `DecentEthRouter`, and `DcntEth`, registers `DcntEth`, and configures destination bridges/trusted remotes. It does not configure `setDecentBridgeAdapter`. This establishes that the core bridge repository has a permissionless/unconfigured mode in its shown setup; it does not establish whether a separate UTB fee-collecting integration should or did use that mode.

## Audit-snapshot adapter (lineage only)

`DecentBridgeAdapter.audit-snapshot.sol` was fetched read-only from the official C4 snapshot repository `code-423n4/2024-01-decent`, commit `5d1962143ee566e7f9354b735bff3492b8f82761`, path `src/bridge_adapters/DecentBridgeAdapter.sol`; local SHA-256 is `a47f1c34f79b866435ac76736123e3b68e51dad43c265eca83dd3e7f175dd018`. It is useful to confirm the audit-time call chain and `onlyUtb` on the adapter's `bridge()` entrypoint. It is not the matching adapter for the fixed router: this snapshot invokes `router.bridgeWithPayload` with six arguments, while the fixed router interface has seven (including `_refundAddress`). Therefore it cannot establish that a particular deployed adapter or deployment setup matches the fixed router version.

The official report's M-02 section independently describes the UTB fee collection → `callBridge` → `DecentBridgeAdapter.bridge` → `DecentEthRouter.bridgeWithPayload` flow and recommends restricting the router entrypoint to the adapter. Source: https://code4rena.com/reports/2024-01-decent#m-02-users-can-use-the-protocol-freely-without-paying-any-fees-by-calling-the-decentethrouterbridgewithpayload-function-directly

## Scope consequence

The router modifier rejects untrusted callers after a nonzero adapter is set, but accepts every caller while that storage slot is zero. The constructor leaves it zero, and the setter is owner-only. The fixed repository's shown core-bridge deployment/setup sequence does not set the adapter, consistent with a permissionless core-bridge mode. No reviewed source proves that a UTB fee-collecting deployment runs with the adapter at zero, or that all such deployments configure it before routing is enabled. The actual charged-mode deployment behavior is therefore unresolved. The broader adapter/UTB integration and deployed configuration remain unverified.
