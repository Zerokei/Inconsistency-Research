# TraitForge H-06 additional immutable context

Retrieved through the GitHub connector from `TraitForge/traitforge-contracts` at immutable commit `790fa26669c442b21bc6041aa9eeee8bfd04d4c6` on 2026-10-29. This is the same commit recorded as the fixed source origin in the case metadata. The local fixed files themselves were read in full and hash-checked separately.

## Interfaces

- `contracts/EntropyGenerator/IEntropyGenerator.sol` (Git blob `b41267f69fea50e549d9245c6097f19a2d472600`, entire file read): `setAllowedCaller` and `writeEntropyBatch` are declared without interface-level access restrictions; `getNextEntropy` and `initializeAlphaIndices` are also exposed without role metadata. Runtime modifiers in the implementation therefore determine the actual boundary.
- `contracts/TraitForgeNft/ITraitForgeNft.sol` (Git blob `9992289135671cd283bfc3c56b13e4750c015a95`, entire file read): declares mint, burn, forge, dependency setters and ERC721-derived interface; implementations must be checked for authorization.
- `contracts/EntityForging/IEntityForging.sol` (Git blob `eca91eb902603e649648f21dd3589aff36129e57`, entire file read): exposes listing/forging methods and getters.
- `contracts/Airdrop/IAirdrop.sol` (Git blob `c820cd53f7b7dd4a24b27befccccc6ee4212754f`, entire file read): exposes balance accounting methods used by the NFT contract.

## Callback/dependency implementations

- `contracts/EntityForging/EntityForging.sol` (Git blob `35df4070fc594e9f355a2d6fdc8fbc43b1136cdd`, entire file returned/read): constructor binds the NFT address; owner-only setters configure nuke fund, tax and fee policy; `listForForging` checks `ownerOf(tokenId) == msg.sender`; `forgeWithListed` checks merger ownership and calls `nftContract.forge`; `cancelListingForForging` accepts the NFT contract itself or the token owner. The NFT's transfer hook cancellation callback is therefore limited to that intended caller.
- `contracts/Airdrop/Airdrop.sol` (Git blob `084c17e9e7af0980a5b3e657bac956a6e375f0e2`, entire file returned/read): `addUserAmount`/`subUserAmount` and start/configuration actions are owner-only; `claim` is permissionless but pays the caller's own accounting balance. This is the fixed-commit implementation, not proof of deployment wiring.

These connector-returned sources were read for authorization and callback behavior. The local note records Git blob IDs rather than locally recomputed SHA-256 of connector response bytes; no upstream source was substituted into `datasets/`.
