"""Recover the signer of the public Quixotic PoC's SellOrder.

Offline verification only; no EVM execution or chain-state access.
Run using uv run --offline --no-project --with eth-account --with eth-abi python.
"""

import hashlib
import json
import re
from pathlib import Path

from eth_abi import encode
from eth_account import Account
from eth_account.messages import encode_defunct, encode_typed_data
from eth_utils import keccak

ROOT = Path(__file__).resolve().parents[4]
SOURCE = ROOT / "datasets/DeFiHackLabsCVEs/opt@0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6/source_code/MainContractFlattened.sol"
SELLER = "0x0A0805082EA0fc8bfdCc6218a986efda6704eFE5"
BUYER = "0x4D9618239044A2aB2581f0Cc954D28873AFA4D7B"
SIGNATURE = "0x28bc2ff1634b13821eac466ef6875c44f1f556d00d3cafce02da07b217da395131294339d96a01922b83f8e3c67e74652198b3a6db79d7ddd48807b9ec6ae0491c"


def hx(value):
    return "0x" + value.hex()


def main():
    source = SOURCE.read_text()
    type_string = re.search(r'bytes32 SELLORDER_TYPEHASH = keccak256\(\s*"([^"]+)"', source)[1]
    expected_type = "SellOrder(address seller,address contractAddress,uint256 tokenId,uint256 startTime,uint256 expiration,uint256 price,uint256 quantity,uint256 createdAtBlockNumber,address paymentERC20)"
    assert type_string == expected_type
    assert 'keccak256("EIP712Domain(string name,string version)")' in source
    assert 'return recoveredAddress == sellOrder.seller;' in source
    message = {
        "seller": SELLER,
        "contractAddress": "0xbe81eabDBD437CbA43E4c1c330C63022772C2520",
        "tokenId": 1,
        "startTime": 0,
        "expiration": 2**256 - 2,
        "price": 2736191871050436050944,
        "quantity": 1,
        "createdAtBlockNumber": 2**256 - 2,
        "paymentERC20": "0x4200000000000000000000000000000000000042",
    }
    fields = [
        {"name": name, "type": typ}
        for typ, name in [field.split(" ") for field in type_string.removeprefix("SellOrder(").removesuffix(")").split(",")]
    ]
    typed_data = {
        "types": {
            "EIP712Domain": [{"name": "name", "type": "string"}, {"name": "version", "type": "string"}],
            "SellOrder": fields,
        },
        "primaryType": "SellOrder",
        "domain": {"name": "Quixotic", "version": "4"},
        "message": message,
    }
    signable = encode_typed_data(full_message=typed_data)
    digest = keccak(b"\x19" + signable.version + signable.header + signable.body)
    recovered = Account.recover_message(signable, signature=SIGNATURE)
    manual_domain = keccak(encode(["bytes32", "bytes32", "bytes32"], [keccak(text="EIP712Domain(string name,string version)"), keccak(text="Quixotic"), keccak(text="4")]))
    manual_struct = keccak(encode(["bytes32"] + [field["type"] for field in fields], [keccak(text=type_string)] + [message[field["name"]] for field in fields]))
    manual_digest = keccak(b"\x19\x01" + manual_domain + manual_struct)
    checks = {
        "manual_domain_matches_typed_encoder": manual_domain == signable.header,
        "manual_struct_matches_typed_encoder": manual_struct == signable.body,
        "manual_digest_matches_typed_encoder": manual_digest == digest,
        "recovered_signer_equals_seller": recovered.lower() == SELLER.lower(),
        "recovered_signer_differs_from_buyer": recovered.lower() != BUYER.lower(),
        "buyer_not_in_signed_type": not any(f["name"] == "buyer" for f in fields),
    }
    result = {
        "poc_url": "https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2022-07/Quixotic_exp.sol",
        "source_file": str(SOURCE.relative_to(ROOT)),
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "signed_type": type_string,
        "domain_separator": hx(manual_domain),
        "struct_hash": hx(manual_struct),
        "digest": hx(digest),
        "recovered_signer": recovered,
        "seller": SELLER,
        "buyer": BUYER,
        "signature": SIGNATURE,
        "order": {k: str(v) if isinstance(v, int) else v for k, v in message.items()},
        "checks": checks,
        "all_passed": all(checks.values()),
        "scope": "Offline EIP-712 reconstruction and ECDSA recovery from public PoC parameters; not an EVM replay or independent on-chain receipt validation.",
    }
    (Path(__file__).parent / "signature-recovery.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    assert all(checks.values())


if __name__ == "__main__":
    main()
