# AnyswapV6Router source check

- Official repository: https://github.com/anyswap/anyswap-v1-core
- Immutable commit: `36d85e128401f362c4d194714006914cf0cf6690`
- Path: `contracts/AnyswapV6Router.sol`
- Retrieved through GitHub connector at that exact commit; complete 556-line source inspected.
- Connector source SHA-1 blob: `7973d9278953c2bd0aec5dd993e98a0c6e419882`.
- Local fixed file SHA-256: `dac89fee6272a18e9264e809a623693a214106da11a95112abc7c553d107253e`.
- No imports; libraries and interfaces used by the router are included in the flattened file. The implementations of Anyswap bridge tokens, WNATIVE, and SushiSwap pairs/factory are not included.

Relevant behavior: `anySwapOutUnderlying` overloads at lines 310-313 and 333-336 call `safeTransferFrom(msg.sender, token, amount)`. This V6 source contains no `permit`, `transferWithPermit`, or `anySwapOutUnderlyingWithPermit` selector. The router's cross-chain mint/swap-in functions remain restricted by `onlyMPC`; user-initiated burn/underlying/native outflows use `msg.sender` as the token owner or payment source.

This is a later official router implementation, not proof that the source was deployed at the incident address. The incident materials describe the old router's approvals as requiring user revocation. No deployment or chain-state inference is made from the source check.
