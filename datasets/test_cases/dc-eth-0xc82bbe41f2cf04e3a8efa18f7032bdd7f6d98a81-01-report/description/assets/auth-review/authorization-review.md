# TIME: independent authorization review

Reviewed 2026-10-22. This note independently reads the frozen Forwarder source and the recovered callee sources. Callee provenance and historical implementation binding are recorded separately by the source-recovery review. No website or dataset classification is changed here.

## Corrected root cause

The Forwarder does not accept an arbitrary forged outer `req.from`. Its `verify()` hashes the complete request, including `req.from` and the hash of `req.data`, and requires both the corresponding nonce and a recovered signer equal to `req.from`. An attacker may sign a request as the attacker and include arbitrary nested bytes, but this does not establish authorization by an address embedded in those bytes.

The defect is in the recipient's integration of ERC-2771 identity recovery with self-delegatecall batching. The Forwarder appends the authenticated outer signer to the complete multicall payload. `multicall()` subsequently uses each attacker-supplied element as the complete calldata for a self-delegatecall, without propagating that authenticated suffix. The delegatecall preserves `msg.sender` as the trusted Forwarder. The recipient therefore trusts the current frame's final 20 bytes, even though these bytes were supplied inside an untrusted array element rather than appended by the Forwarder. The effective sender becomes the attacker-selected victim.

This distinction remains true with TIME's minimal proxy: delegatecalls through its implementation, and back through the proxy during the self-call, preserve the Forwarder as `msg.sender`. The statement that the self-delegatecall makes TIME itself the sender is incorrect.

## Local source evidence

Paths below are relative to the repository root.

| Evidence | Source |
| --- | --- |
| Request includes all operation fields and signer data; nonce and recovered signer are checked | `datasets/DeFiHackLabsCVEs/eth@0xc82BbE41f2cF04e3a8efA18F7032BDD7f6d98a81/source_code/MainContractFlattened.sol`, lines 330–368, especially 350–355 and 363–368 |
| Recipient combines ERC-2771 context, Multicall and ERC20Burnable | `callee/sources/contracts/token/TokenERC20.sol`, lines 31–42 |
| Initializer stores configured trusted forwarders | `callee/sources/contracts/token/TokenERC20.sol`, lines 78–89; `callee/sources/contracts/openzeppelin-presets/metatx/ERC2771ContextUpgradeable.sol`, lines 20–27 |
| Effective-sender override chooses ERC-2771 recovery | `callee/sources/contracts/token/TokenERC20.sol`, lines 272–280 |
| Trusted EVM sender causes final-20-byte identity extraction | `callee/sources/contracts/openzeppelin-presets/metatx/ERC2771ContextUpgradeable.sol`, lines 30–39 |
| Batched elements are self-delegatecalled without the authenticated outer suffix | `callee/sources/node_modules/@openzeppelin/contracts-upgradeable/utils/MulticallUpgradeable.sol`, lines 23–28 and 37–43 |
| Public burn binds the account to the effective sender | `callee/sources/node_modules/@openzeppelin/contracts-upgradeable/token/ERC20/extensions/ERC20BurnableUpgradeable.sol`, lines 26–27 |
| Separate delegated burn explicitly spends allowance | The same ERC20Burnable file, lines 41–43 |
| Internal burn subtracts the resolved account's balance and total supply | `callee/sources/node_modules/@openzeppelin/contracts-upgradeable/token/ERC20/ERC20Upgradeable.sol`, lines 285–299 |
| Transfer-role hook excludes burns, whose recipient is zero | `callee/sources/contracts/token/TokenERC20.sol`, lines 125–134 |

The `callee/` paths in this table are under `docs/analysis/2026-10-22-time-callee-reanalysis/`.

## What the own-burn entry means

The vulnerable entry is `burn(uint256)`, not an unrestricted `burn(address,uint256)`. Its source already expresses the rule that users burn their own tokens through `_msgSender()`. A caller should not need allowance to burn its own balance. Adding an allowance check to this entry does not address the shared identity corruption, which can affect other sensitive operations using the same identity recovery.

The desired binding can be stated without assuming an administrator-only mint/burn policy: the effective sender used by every forwarded subcall must be the signer authenticated for the forwarded request, rather than an address selected inside subcall data.

## Pattern comparison

**Recommend Authorization Enforcement Gap.** The current definition explicitly covers incorrect identity data and execution handoff within an existing authorization mechanism. Here the trusted-Forwarder check is executed, but its accompanying identity context is not preserved across the batch boundary. The failure can be derived from the mechanism itself and does not require inventing a new role policy.

- **Incorrect Authorization Subject:** less precise under the existing Lens M-08 precedent. There the code selects a real operator's security state where the asset owner's state was required. Here the recipient selects the intended effective-caller abstraction, but its claimed identity is attacker-forged because context integrity was lost.
- **Inconsistent Authorization Constraints:** direct and batched calls differ in protection, but this is not best described as one independent entry omitting an otherwise applicable check. The shared identity extractor executes against a corrupted context.
- **Unauthorized Asset Disposition:** describes the unauthorized destruction of pool assets as an effect. It does not identify why a self-burn function with no externally supplied account can target another account, and the same root cause need not be restricted to asset disposition.

No additional Pattern is necessary solely to name forwarding or delegatecall. Those operations explain the faulty identity binding, rather than establishing a separate authorization policy.

## Primary references and repair evidence

[ERC-2771](https://eips.ethereum.org/EIPS/eip-2771) specifies the authenticated signer suffix and the trusted-Forwarder check. [Solidity's delegatecall documentation](https://docs.soliditylang.org/en/v0.8.23/introduction-to-smart-contracts.html#delegatecall-and-libraries) confirms that delegatecall preserves `msg.sender` and `msg.value`.

[OpenZeppelin's incident disclosure](https://www.openzeppelin.com/news/arbitrary-address-spoofing-vulnerability-erc2771context-multicall-public-disclosure) identifies the same TIME attack transaction and explains the incompatible integration. Its repair preserves authenticated context in every subcall. [OpenZeppelin v4.9.5 Multicall](https://github.com/OpenZeppelin/openzeppelin-contracts/blob/v4.9.5/contracts/utils/Multicall.sol) appends the verified outer suffix after each nested payload, so an attacker-provided trailer is no longer the identity-bearing last suffix. This preserves permissionless relaying and batching.

Use v4.9.5 or v5.0.1 as repair references. The [v4.9.5 changelog](https://github.com/OpenZeppelin/openzeppelin-contracts/blob/v4.9.5/CHANGELOG.md) documents that v4.9.4 accidentally retained a duplicated delegatecall, corrected the following day. The reference repair is not evidence that TIME itself was upgraded after the incident.

This review does not independently execute the exploit or assert historical trusted-Forwarder storage values; transaction and state evidence are handled separately.
