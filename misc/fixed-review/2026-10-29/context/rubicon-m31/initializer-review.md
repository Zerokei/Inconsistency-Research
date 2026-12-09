# Rubicon M-31: initialization context

These same-commit official GitHub sources were read through the GitHub connector at `RubiconDeFi/rubi-protocol-v2` commit `baf14b2a9a83da7416466133dcfa1ba3c0690e7a`.

- `contracts/proxy/RubiconProxy.sol`, lines 1-8: `RubiconProxy` is an abstract wrapper inheriting OpenZeppelin `TransparentUpgradeableProxy`; this file defines no deployment helper or initialization data.
- `test/ProtocolDeployment.ts`, lines 7-48: the fixture directly deploys `RubiconMarket`, then calls `initialize(FEE_TO)` as the same first signer before other market use. A preceding comment says proxy-wrapping helpers are not yet implemented.
- The frozen commit tree contains that proxy wrapper and test fixture but no deployment script. Thus the tested direct-deployment order is known, while production proxy construction/initializer calldata is not.

The fixed contract's `initialize(address)` is public, has only a one-time `initialized` check, and sets both `feeTo` and `owner = msg.sender` (fixed `RubiconMarket.sol`, lines 700-717). If an instance or proxy is ever made callable before initialization, the first caller could become owner and then call the `auth`-guarded fee and dust setters. That is a concrete conditional path, but the checked same-commit materials do not establish an uninitialized production deployment or that this v2 source was deployed at all. It remains a deployment-context question, not a confirmed finding against the source snapshot.

Source URLs:

- https://github.com/RubiconDeFi/rubi-protocol-v2/blob/baf14b2a9a83da7416466133dcfa1ba3c0690e7a/contracts/proxy/RubiconProxy.sol
- https://github.com/RubiconDeFi/rubi-protocol-v2/blob/baf14b2a9a83da7416466133dcfa1ba3c0690e7a/test/ProtocolDeployment.ts
