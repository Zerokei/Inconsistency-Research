# Orbit EthVault implementation source retrieval

Retrieved for implementation `0xC3430BC8C2C05FC6b42114BF7F82a3e2f3Ee9454` on Ethereum mainnet on 2026-10-22 (Asia/Shanghai). No frozen dataset files were changed.

- Etherscan page: https://etherscan.io/address/0xc3430bc8c2c05fc6b42114bf7f82a3e2f3ee9454#code — raw `etherscan-c343.html`; its displayed source and ABI were extracted into `c343-etherscan-source.sol` and `c343-etherscan-abi.json`. Page displays Source Code Verified Exact Match.
- Blockscout API: https://eth.blockscout.com/api/v2/smart-contracts/0xc3430bc8c2c05fc6b42114bf7f82a3e2f3ee9454 — raw `blockscout-c343.json`; source, ABI, creation/runtime bytecode and compilation fields extracted alongside it. Blockscout flags partial verification.
- Sourcify v2: https://sourcify.dev/server/v2/contract/1/0xc3430bc8c2c05fc6b42114bf7f82a3e2f3ee9454?fields=all — raw `sourcify-v2.json`; original response includes on-chain/recompiled bytecode, compiler input, source, metadata, deployment provenance and ABI. Legacy repository paths returned 404.

The three services return identical Solidity source after CRLF/LF normalization. Etherscan and Blockscout ABIs are identical. Source is a verified-source retrieval, not decompiled or manually reconstructed code. Contract name `EthVaultImpl`, version string `EthVault20230511A`, compiler `0.5.0+commit.1d4f565a`, optimizer enabled with 1 run, EVM target byzantium.

Sourcify records creation and runtime result `match`, not `exact_match`: the recompiled bytecode differs in CBOR auxiliary metadata. Runtime executable bytes before offset 23513 match; creation bytes before offset 23555 match. Both reported on-chain bytecodes exactly match Blockscout and Etherscan displayed bytecode. This document does not claim an independent local compiler run or independent historical RPC check. See `c343-cross-source-checks.json`.

The implementation exposes the 11-argument `withdraw(address,string,bytes,address,address,bytes32[],uint256[],bytes,uint8[],bytes32[],bytes32[])`, selector `0x2ac5ab1b`, including `bytes data`. The old dataset implementation has a different 10-argument ABI. Historical proxy-to-implementation binding is being checked separately by the root agent.

Key source locations (LF extraction, `c343-etherscan-source.sol`): storage 155-210; authorization modifiers 225-238; version 242-244; withdrawal 474-523; NFT withdrawal 526-567; signer verification 569-589; token transfer balance checks 599-608.
