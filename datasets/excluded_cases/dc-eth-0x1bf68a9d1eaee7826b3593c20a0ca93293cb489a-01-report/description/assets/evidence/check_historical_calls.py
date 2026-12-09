"""Read-only eth_call checks against the historical Orbit vault state.

Run with uv run --offline --no-project --with eth-abi==6.0.0
--with eth-keys==0.8.0 --with pycryptodome python <this file>.
No transaction is signed or broadcast. eth_call changes are discarded.
"""

import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen

from eth_abi import decode, encode
from eth_utils import keccak

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "evidence"
PROVIDER = "https://rpc.mevblocker.io"
BLOCK = hex(18_908_049)
AFTER = hex(18_908_050)
TYPES = ["address", "string", "bytes", "address", "address", "bytes32[]",
         "uint256[]", "bytes", "uint8[]", "bytes32[]", "bytes32[]"]


def selector(signature):
    return keccak(text=signature)[:4]


def main():
    initial = json.loads((OUT / "mevblocker-initial-rpc.json").read_text())
    tx = next(x["result"] for x in initial if x["id"] == 1)
    raw = bytes.fromhex(tx["input"][2:])
    args = list(decode(TYPES, raw[4:]))
    cases = []

    def withdrawal(name, values, expected_success, sender=None, block=BLOCK):
        data = "0x" + (raw[:4] + encode(TYPES, values)).hex()
        cases.append({"name": name, "method": "eth_call", "params": [
            {"from": sender or tx["from"], "to": tx["to"], "data": data,
             "gas": hex(2_000_000)}, block], "expectedSuccess": expected_success})

    withdrawal("original-seven-signatures", args, True)
    values = copy.deepcopy(args)
    values[8:] = [[], [], []]
    withdrawal("empty-signatures", values, False)
    for count in (1, 6):
        values = copy.deepcopy(args)
        values[8:] = [list(a[:count]) for a in args[8:]]
        withdrawal(f"only-{count}-signature", values, False)
    values = copy.deepcopy(args)
    values[8:] = [[a[0]] * 7 for a in args[8:]]
    withdrawal("same-signer-seven-times", values, False)
    values = copy.deepcopy(args)
    values[8:] = [[27] * 7, [bytes(32)] * 7, [bytes(32)] * 7]
    withdrawal("invalid-signatures", values, False)
    values = copy.deepcopy(args)
    values[6] = list(values[6])
    values[6][0] -= 1
    withdrawal("smaller-amount-same-signatures", values, False)
    values = copy.deepcopy(args)
    values[3] = "0x000000000000000000000000000000000000dead"
    withdrawal("different-recipient-same-signatures", values, False)
    values = copy.deepcopy(args)
    values[7] = b"\x01"
    withdrawal("different-data-same-signatures", values, False)
    withdrawal("different-relayer-same-approved-message", args, True,
               sender="0x000000000000000000000000000000000000dead")
    withdrawal("original-after-inclusion", args, False, block=AFTER)

    signature_check = json.loads((ROOT / "audit/signature-check.json").read_text())
    for signer in signature_check["signers"]:
        address = signer["address"]
        cases.append({"name": "isOwner-" + address, "method": "eth_call",
                      "params": [{"to": tx["to"], "data": "0x" + (
                          selector("isOwner(address)") + encode(["address"], [address])
                      ).hex()}, BLOCK], "expectedValue": 1})
    for name, block, expected in (("withdrawal-unused-before", BLOCK, 0),
                                  ("withdrawal-used-after", AFTER, 1)):
        cases.append({"name": name, "method": "eth_call", "params": [
            {"to": tx["to"], "data": "0x" + (
                selector("isUsedWithdrawal(bytes32)") + bytes.fromhex(
                    signature_check["withdrawalHash"][2:])
            ).hex()}, block], "expectedValue": expected})

    request = [{"jsonrpc": "2.0", "id": i, "method": c["method"],
                "params": c["params"]} for i, c in enumerate(cases, 1)]
    q = Request(PROVIDER, data=json.dumps(request).encode(), headers={
        "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    with urlopen(q, timeout=45) as response:
        returned = json.loads(response.read())
    record = {"provider": PROVIDER,
              "retrievedAt": datetime.now(timezone.utc).isoformat(),
              "request": request, "response": returned}
    (OUT / "historical-counterfactual-rpc.json").write_text(
        json.dumps(record, indent=2) + "\n")
    by_id = {r["id"]: r for r in returned}
    results = []
    for i, case in enumerate(cases, 1):
        r = by_id[i]
        if "expectedSuccess" in case:
            succeeded = "result" in r and "error" not in r
            matched = succeeded == case["expectedSuccess"]
        else:
            succeeded = "result" in r and "error" not in r
            matched = succeeded and int(r["result"], 16) == case["expectedValue"]
        results.append({"name": case["name"], "matched": matched,
                        "expectedSuccess": case.get("expectedSuccess"),
                        "expectedValue": case.get("expectedValue"),
                        "result": r.get("result"), "error": r.get("error")})

    runtime_response = json.loads(
        (OUT / "historical-implementation-code-response.json").read_text())
    historical_code = bytes.fromhex(runtime_response["result"][2:])
    sourcify = json.loads((ROOT / "retrieval/sourcify-v2.json").read_text())
    onchain = bytes.fromhex(sourcify["runtimeBytecode"]["onchainBytecode"][2:])
    rebuilt = bytes.fromhex(sourcify["runtimeBytecode"]["recompiledBytecode"][2:])
    assert historical_code == onchain
    assert historical_code[:-43] == rebuilt[:-43]
    result = {"scope": "Historical eth_call only; no local fork or signed transactions.",
              "blockBefore": int(BLOCK, 16), "blockAfter": int(AFTER, 16),
              "historicalRuntimeMatchesRetrievedVerifiedRuntime": True,
              "historicalRuntimeSha256": hashlib.sha256(historical_code).hexdigest(),
              "runtimeBytes": len(historical_code),
              "sourcifyRecompiledExecutionBytesMatch": True,
              "metadataSuffixBytesExcluded": 43,
              "sourceCompilationPerformedLocally": False,
              "checks": results, "allChecksMatched": all(r["matched"] for r in results)}
    (OUT / "historical-validation.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    assert result["allChecksMatched"]


if __name__ == "__main__":
    main()
