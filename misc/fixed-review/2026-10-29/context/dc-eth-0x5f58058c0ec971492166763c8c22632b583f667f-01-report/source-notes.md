# Bancor fixed review context notes

Fixed tree is exactly the three files registered in assignments, at Bancor `contracts-solidity` commit `47d8663d720d49aed55710039875070d514baca4`. Their local SHA-256 values match the registered values. Main contract source retains 0.4.26 source, and TokenHandler's `safeTransferFrom` is `internal` at lines 45-47; TokenHolder's owner withdrawal is guarded by inherited `ownerOnly` at lines 28-36.

Additional official source material fetched with GitHub connector, all at the same immutable commit:
- `solidity/contracts/utility/Owned.sol` (Git blob `7eb5fb27f2b1fa5c5578ebd1a022cfcead3fb01b`): constructor sets owner to deployer; ownership transfer initiated only by owner and accepted by nominated `newOwner`; `ownerOnly` checks `msg.sender == owner`.
- `solidity/contracts/utility/Utils.sol` (Git blob `723cfdb7c8e23a6491bc948f4cd267719e7f5946`): address and non-self guards only.
- `solidity/contracts/utility/ContractRegistryClient.sol` (Git blob `e7948e61d3e180ffbd6f8493bd0600ffbb6b50ea`): `updateRegistry` is permissionless unless owner has enabled `onlyOwnerCanUpdateRegistry`; replacement must be reported by current registry and nonzero. `restoreRegistry` and changing the restriction are owner-only.
- `solidity/contracts/utility/ReentrancyGuard.sol` (Git blob `11ef298dc3b9bd9774e310c91b09fc2b3985ac40`): `protected` serializes guarded conversion path.

These were read from `https://github.com/bancorprotocol/contracts-solidity/blob/47d8663d720d49aed55710039875070d514baca4/<path>` using GitHub fetch-file. The connector returned complete source text and Git blob IDs. They are summarized here rather than represented as local source files; imported interfaces and converter/BancorX/registry implementations, deployment ownership, registry configuration and live wiring remain outside the saved case context. Thus no claim is made that the full deployment trust graph was reviewed.
