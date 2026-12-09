# EigenLayer historical compiler inputs

These four Solidity Standard JSON compiler inputs were reconstructed from the `metadata` and exact source contents returned by Sourcify v2 for implementation addresses directly observed in EIP-1967 slots at Ethereum block `18448168`.

The inputs cover StrategyManager, DelegationManager, Slasher, and the common Strategy implementation. Each retains its own compiler settings and complete source-unit contents. `manifest.json` records source-unit counts, compiler versions, Sourcify match status, byte sizes, and hashes.

AstridProtocol vulnerability implementations `0x4D5B…79E0C` and dataset-registered source `0xa9f08…` are deliberately excluded. They remain evidence under `sources/` and must not be added to fixed context.
