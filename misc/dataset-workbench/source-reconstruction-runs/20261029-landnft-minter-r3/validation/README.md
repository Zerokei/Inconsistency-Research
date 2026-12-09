# Local Minter runtime differential validation

This harness compares the recovered 1,038-byte historical runtime against the semantic reconstruction in `../files/Minter.readable.sol`. It runs in a local EthereumJS VM only; it does not contact an RPC, deploy to a chain, compile or execute the historical exploit, or call a model service.

The pinned toolchain is Solidity `0.8.19` and `@ethereumjs/vm` `7.2.1`. Install dependencies into an isolated prefix, then set `NODE_PATH` when running:

```sh
cp package.json /private/tmp/landnft-minter-evm-validation/package.json
npm install --prefix /private/tmp/landnft-minter-evm-validation --no-audit --no-fund
NODE_PATH=/private/tmp/landnft-minter-evm-validation/node_modules node run_differential.cjs
```

The script compiles the reconstruction and a state-observing mock target with the pinned compiler. For the original side, it installs the exact recovered runtime and initializes slot 0 from the bound creation transaction. It also executes the original creation input and verifies the runtime and slot 0. Each behavior case is run against a fresh VM for both implementations.

Covered behavior: the three selectors (`0x8b7584a2`, `0xb810fb43`, `0xe467f7e0`), paired recipient/amount forwarding, arbitrary outer caller, empty arrays, length mismatch, out-of-bounds getter, zero/codeless target, downstream revert propagation and transaction rollback, unknown/short calldata, and nonzero `msg.value`.

Any byte-level revert-data differences are reported. A successful comparison supports the tested runtime behavior; it does not establish recovered source identity or full equivalence for untested malformed ABI encodings, gas, or block-specific EVM rules.
