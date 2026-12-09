# mimo-h2 supplementary context

All GitHub sources below were fetched read-only through the GitHub connector at immutable commit `5a63c76ed74186d11d3adb361d3b3aacefa7795e` of `mimo-capital/2022-08-mimo`, except the audited managed action, fetched from immutable audit commit `9adf46f2efc61898247c719f2f948b41d5d62bbe` of `code-423n4/2022-08-mimo`.

The adjacent Solidity files are the connector-returned UTF-8 source text saved in this context directory. Their SHA-256 values are recorded in `reviews/mimo-h2.json`.

Relevant paths reviewed:

- `MIMOProxyFactory.sol`: `getCurrentProxy` reads `_currentProxies[owner]`, whose unset mapping value is zero; deployment, ownership transfer/claim, permission clearing and min-gas setter use owner/pending-owner checks. The `deploy` function establishes the proxy/owner mapping.
- `MIMOProxy.sol`: `execute` requires the proxy owner or a target-and-selector permission from its guard before delegatecall.
- `MIMOProxyGuard.sol`: `setPermission` requires proxy owner or the proxy itself.
- `MIMOAutoRebalance.sol`: permissionless `rebalance` is conditioned on owner-configured automation parameters and pre/post safety checks; Aave callback requires this contract as initiator and configured lending pool as caller, then routes operation through the proxy.
- `MIMOManagedRebalance.sol`: `rebalance` requires manager allowlisting, active vault management, selected-manager identity, nonzero amount, daily limit and debt bound; callback checks initiator and lending pool.
- `MIMORebalance.sol`: flashloan callback requires the current owner proxy as initiator and the configured lending pool as caller. `rebalanceOperation` is an external delegatecall target and its wider behavior depends on the absent core implementation and deployment permissions.
- `MIMOPausable.sol`: pause/unpause use inherited owner check.
- `Audited-MIMOManagedAction.sol`: audited-commit `setManagement` contains the same zero-address equality bypass and manager allowlist check; this corroborates the management counterpart but the registered buggy file only preserves the automated action excerpt.

The official commit tree and `IVaultsDataProvider` interface show the interface but no concrete `vaultsData` implementation in this repository; core state implementation is external/configured. The local fixed files also omit imports and interfaces, so they are not independently compilable. The saved external sources close the proxy and rebalance entry paths useful for this review, but do not establish deployed addresses, initialization/configuration state, external core authorization behavior, or a complete project-wide authorization audit. No project code was executed.
