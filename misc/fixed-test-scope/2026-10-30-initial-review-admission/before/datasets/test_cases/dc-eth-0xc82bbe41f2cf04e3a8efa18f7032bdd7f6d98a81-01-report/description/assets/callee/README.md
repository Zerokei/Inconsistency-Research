# TIME callee source recovery

This directory preserves the actual downstream callee code for the Forwarder incident; it does not alter the frozen dataset or website.

## Address and historical binding

- Execution/storage address (TIME): `0x4b0e9a7da8bab813efae92a6651019b8bd6c0a29`.
- Etherscan identifies TIME as a minimal proxy with implementation `0x303A41300BAEb37A1028Af017B17B8A6edC3066a`.
- Implementation contract: `contracts/token/TokenERC20.sol:TokenERC20`, compiler `0.8.12+commit.f00d7308`, optimizer enabled, 490 runs, EVM London.
- The original TIME deployment transaction `0xa5b20b62bb05673b66aae01c2e0e4d53e96a9e767b9cc0020f41756d348e12c4`, block **17319333**, **2023-05-23 03:40:23 UTC**, independently binds TIME to that implementation in both the `deployProxyByImplementation` argument and the factory `ProxyDeployed` log (index 272).
- Its initialization data names token `Time` / symbol `TIME`, and initializes trusted forwarders to `[0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81, 0x84a0856b038eaad1cc7e297cf34a7e72685a8693]`. Thus the incident's Forwarder was deliberately trusted at deployment, before the attack.

`time-creation-decoded.json` retains the complete factory calldata, extracted initialization calldata, and decoded arguments. `time-creation-transaction-etherscan.html` is the raw page; its plain text evidence is in `time-creation-transaction-text.txt` (deployment block/time around lines 164–168, input around 238–265, implementation/proxy event around 327–358).

## Source verification

The implementation is not itself a proxy according to Sourcify. Sourcify reports **exact_match** for its creation and runtime bytecode; the returned onchain and recompiled bytecodes are identical, with **no transformations**, including no metadata substitutions. The implementation deployed at block **15584730**; Sourcify verified it at **2025-06-21T17:08:15Z**. Verification date is later than the incident; the fixed implementation's deployment and the original TIME factory transaction establish historical relevance.

All **38** source files agree byte for byte across three responses: the actual implementation's Sourcify response, its Etherscan source page, and the implementation code rendered on the TIME proxy's Etherscan page. The extracted standard JSON input contains the same source contents. `source-manifest.json` preserves independently computed SHA-256 hashes for those three source representations and each metadata-declared Keccak-256 value. Metadata Keccak-256 values were retained rather than independently recalculated.

No local compilation was run. Sourcify's match assertions and returned bytecode equality were checked; this is not a claim of independent local reproduction. The TIME proxy itself returned HTTP 404 from Sourcify. We did not retrieve raw TIME proxy runtime at the attack block. Explorer minimal-proxy identification plus original factory calldata/event provide the proxy binding; no raw proxy-bytecode verification is claimed.

## Exact source path of the identity confusion

Paths below are relative to `sources/`; original content and line numbers are preserved.

1. `contracts/token/TokenERC20.sol:32–42`: composes ERC2771Context, Multicall and ERC20Burnable. `initialize` is at 78–104; it sends `_trustedForwarders` to ERC2771 initialization at 89.
2. `contracts/openzeppelin-presets/metatx/ERC2771ContextUpgradeable.sol:20–23`: sets trusted-forwarder mapping; `30–39` authenticates the immediate `msg.sender` as a trusted forwarder then interprets the **current calldata's last 20 bytes** as `_msgSender()` (assembly at 34).
3. `node_modules/@openzeppelin/contracts-upgradeable/utils/MulticallUpgradeable.sol:23–29`: each caller-supplied `data[i]` is self-delegated without appending/preserving the authenticated outer suffix (`26`); the actual `target.delegatecall(data)` is at `41`.
4. `contracts/token/TokenERC20.sol:272–280`: explicitly resolves `_msgSender()` to the ERC2771 implementation.
5. `node_modules/@openzeppelin/contracts-upgradeable/token/ERC20/extensions/ERC20BurnableUpgradeable.sol:26–28`: `burn(amount)` uses `_burn(_msgSender(), amount)`. Unlike `burnFrom`, it is a self-burn entry point, so it does not check allowance; its safety relies on the identity supplied by `_msgSender()` being authentic.

EVM `delegatecall` preserves the existing **`msg.sender = trusted Forwarder`** and TIME execution/storage address. It replaces `msg.data` with the selected inner `data[i]`. Consequently, ERC2771's trusted-forwarder branch still executes inside `burn`, but reads the attacker-chosen inner suffix instead of the outer request's verified signer. The bug is not that delegatecall changes `msg.sender` to TIME, nor that the proxy implementation address is the token holder.

## Files

- `sources/`: all 38 original verified Solidity source files with original import paths.
- `metadata.json`, `abi.json`, `standard-input.json`, `storage-layout.json`, `signatures.json`: extracted complete compiler and interface artifacts.
- `implementation-sourcify.json`: raw `fields=all` response, including original metadata, source contents, bytecodes, compilation output and deployment data.
- `implementation-creation-bytecode.hex`, `implementation-runtime-bytecode.hex`: extracted returned onchain bytecodes.
- `time-etherscan.html`, `implementation-etherscan.html`: raw explorer source pages; `*-etherscan-extracted.json` retains parsed source contents and ABI preblocks.
- `time-creation-transaction-etherscan.html`, `time-creation-transaction-text.txt`, `time-creation-decoded.json`: original deployment evidence and transparent local decode.
- `validation.json`, `source-manifest.json`, `provenance.json`, `file-manifest.json`: verification results, source-level comparisons, retrieval sources and saved-file hashes.
- `*-retrieval-summary.json`: HTTP results, including the TIME proxy's Sourcify 404.
