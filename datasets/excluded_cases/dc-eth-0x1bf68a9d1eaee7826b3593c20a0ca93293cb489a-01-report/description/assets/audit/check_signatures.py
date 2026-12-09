"""Read-only, offline reconstruction of the historical Orbit WBTC withdrawal.

Run from the repository root with:
UV_CACHE_DIR=/private/tmp/codex-uv-cache uv run --offline --no-project \
  --with eth-abi --with eth-keys --with pycryptodome python \
  docs/analysis/2026-10-22-orbit-ethvault-reanalysis/audit/check_signatures.py

This does not execute a fork, generate new signatures, or submit transactions.
The SHA-256 packed message follows the retrieved implementation, line 496.
"""

from pathlib import Path
import hashlib
import json

from eth_abi import decode, encode
from eth_abi.packed import encode_packed
from eth_keys import keys
from eth_keys.constants import SECPK1_N
from eth_utils import keccak


ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "audit"
RPC = ROOT / "evidence/mevblocker-initial-rpc.json"

SIGNATURE = (
    "withdraw(address,string,bytes,address,address,bytes32[],uint256[],"
    "bytes,uint8[],bytes32[],bytes32[])"
)
TYPES = [
    "address", "string", "bytes", "address", "address", "bytes32[]",
    "uint256[]", "bytes", "uint8[]", "bytes32[]", "bytes32[]",
]
NAMES = [
    "hubContract", "fromChain", "fromAddr", "toAddr", "token", "bytes32s",
    "uints", "data", "v", "r", "s",
]


def serializable(value):
    if isinstance(value, bytes):
        return "0x" + value.hex()
    if isinstance(value, (tuple, list)):
        return [serializable(v) for v in value]
    return value


def main():
    rpc = json.loads(RPC.read_text())
    tx = next(item["result"] for item in rpc if item["id"] == 1)
    receipt = next(item["result"] for item in rpc if item["id"] == 2)
    raw = bytes.fromhex(tx["input"][2:])
    selector = keccak(text=SIGNATURE)[:4]
    assert raw[:4] == selector
    decoded = decode(TYPES, raw[4:])
    assert encode(TYPES, decoded) == raw[4:]
    args = dict(zip(NAMES, decoded))
    evidence = ROOT / "evidence"
    chain = decode(["string"], bytes.fromhex(json.loads(
        (evidence / "historical-chain-response.json").read_text()
    )["result"][2:]))[0]
    owners = decode(["address[]"], bytes.fromhex(json.loads(
        (evidence / "historical-owners-response.json").read_text()
    )["result"][2:]))[0]
    owner_set = {owner.lower() for owner in owners}
    required = int(json.loads(
        (evidence / "historical-required-response.json").read_text()
    )["result"], 16)
    poc = json.loads((AUDIT / "poc-inputs.json").read_text())
    args_json = {k: serializable(v) for k, v in args.items()}
    for name, value in args_json.items():
        expected = poc["arguments"][name]
        assert value == expected or (
            isinstance(value, str) and value.lower() == expected.lower()
        ), (name, value, expected)

    gov_id = hashlib.sha256(
        encode_packed(["address", "string", "address"],
                      [args["hubContract"], chain, tx["to"]])
    ).digest()
    assert args["bytes32s"][0] == gov_id

    hash_types = [
        "address", "string", "string", "bytes", "address", "address",
        "bytes32[]", "uint256[]", "bytes",
    ]
    hash_values = [
        args["hubContract"], args["fromChain"], chain, args["fromAddr"],
        args["toAddr"], args["token"], args["bytes32s"], args["uints"],
        args["data"],
    ]
    packed = encode_packed(hash_types, hash_values)
    digest = hashlib.sha256(packed).digest()
    signers = []
    for index, (v, r, s) in enumerate(zip(args["v"], args["r"], args["s"])):
        r_int = int.from_bytes(r)
        s_int = int.from_bytes(s)
        signature = keys.Signature(vrs=(v - 27, r_int, s_int))
        public_key = signature.recover_public_key_from_msg_hash(digest)
        assert signature.verify_msg_hash(digest, public_key)
        signers.append({
            "index": index,
            "address": public_key.to_checksum_address(),
            "validSecp256k1Signature": True,
            "listedHistoricalOwner": public_key.to_address().lower() in owner_set,
            "lowS": 0 < s_int <= SECPK1_N // 2,
            "v": v,
        })
    result = {
        "method": "Offline ABI decoding, packed SHA-256 reconstruction, secp256k1 public-key recovery; no fork execution.",
        "sourceRule": "retrieval/c343-blockscout-source.sol:496,569-588",
        "transactionHash": tx["hash"],
        "blockNumber": int(tx["blockNumber"], 16),
        "receiptStatus": int(receipt["status"], 16),
        "function": SIGNATURE,
        "selector": "0x" + selector.hex(),
        "pocArgumentsExactlyMatchTransaction": True,
        "decodedArguments": args_json,
        "govId": "0x" + gov_id.hex(),
        "packedMessageLength": len(packed),
        "packedMessage": "0x" + packed.hex(),
        "withdrawalHash": "0x" + digest.hex(),
        "signers": signers,
        "distinctRecoveredSignerCount": len({s["address"] for s in signers}),
        "historicalChain": chain,
        "historicalOwners": owners,
        "historicalRequired": required,
        "historicalOwnerCount": len(owners),
        "allRecoveredAddressesListedAsHistoricalOwners": all(s["listedHistoricalOwner"] for s in signers),
        "meetsHistoricalOwnerThreshold": len({s["address"] for s in signers if s["listedHistoricalOwner"]}) >= required,
        "qualificationLimit": "Historical getOwners() confirms membership in the owner list. The implementation checks the isOwner mapping; query that mapping separately for direct confirmation. These data do not establish how signatures were obtained (key theft, signing-service compromise, or another off-chain cause).",
    }
    (AUDIT / "signature-check.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in [
        "transactionHash", "blockNumber", "receiptStatus", "selector",
        "pocArgumentsExactlyMatchTransaction", "withdrawalHash", "signers",
        "distinctRecoveredSignerCount",
        "historicalRequired", "historicalOwnerCount",
        "allRecoveredAddressesListedAsHistoricalOwners", "meetsHistoricalOwnerThreshold",
    ]}, indent=2))


if __name__ == "__main__":
    main()
