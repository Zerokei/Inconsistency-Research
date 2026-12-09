"""Check the saved source records and exact arithmetic of the historical logs.

Run with uv run --offline python <this file>. No network or EVM execution.
"""

import hashlib
import json
import re
import shutil
from decimal import Decimal
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]
SUPPLEMENTAL = ROOT / "vulnerability-atlas/content/supplemental-source/seal-farm"


def contract_declaration(text, name):
    match = re.search(r"\bcontract\s+" + re.escape(name) + r"\b", text)
    start = text.index("{", match.start())
    depth = 0
    for position in range(start, len(text)):
        depth += int(text[position] == "{") - int(text[position] == "}")
        if depth == 0:
            return text[match.start():position + 1]
    raise ValueError(name)


def amount_out(amount, reserve_in, reserve_out):
    return amount * 997 * reserve_out // (reserve_in * 1000 + amount * 997)


events = {event["logIndex"]: event for event in json.loads((BASE / "snx-attack-events.json").read_text())}
sold = events[141]["decoded"]["value"]
received = events[142]["decoded"]["value"]
seal_before_breed = events[143]["decoded"]["reserve0"]
snx_before_breed = events[143]["decoded"]["reserve1"]
minted = events[145]["decoded"]["value"]
farm_swap_out = events[146]["decoded"]["value"]
bought_back = events[155]["decoded"]["value"]
seal_before_trade = seal_before_breed - sold
snx_before_trade = snx_before_breed + received

# Event-consistent historical rate, not a value read from historical storage.
inferred_rate = 8376050000000000
assert seal_before_breed * inferred_rate // 10**18 == minted
assert amount_out(sold, seal_before_trade, snx_before_trade) == received
assert amount_out(minted, seal_before_breed, snx_before_breed) == farm_swap_out
assert events[150]["decoded"]["value"] == minted
assert events[149]["decoded"]["value"] == farm_swap_out
assert events[152]["decoded"]["reserve0"] == seal_before_breed + 2 * minted
assert events[152]["decoded"]["reserve1"] == snx_before_breed
assert amount_out(received, snx_before_breed, seal_before_breed + 2 * minted) == bought_back
profit = bought_back - sold
normal_mint = seal_before_trade * inferred_rate // 10**18
extra_mint = 2 * (minted - normal_mint)
assert 0 < profit < extra_mint

raw_amounts = {
    "initialPoolSEAL": seal_before_trade,
    "initialPoolSNX": snx_before_trade,
    "attackerSoldSEAL": sold,
    "attackerReceivedSNX": received,
    "SEALBalanceBeforeBreed": seal_before_breed,
    "eachActualMintSEAL": minted,
    "breedSNXOutAndReturn": farm_swap_out,
    "attackerBoughtBackSEAL": bought_back,
    "attackerNetSEAL": profit,
    "eachMintWithoutPriorTrade": normal_mint,
    "additionalMintCausedByPriorTrade": extra_mint,
}
text = (BASE / "retrieval/attack-tx.txt").read_text()
block = re.search(r"Status: Success Block: (\d+)", text)
verification = {
    "transaction": "0xddcbc6f146ce81dd2c0104d02c24b75605defa0cbbbca9adfcbae038ba61ad5b",
    "transactionUrl": "https://etherscan.io/tx/0xddcbc6f146ce81dd2c0104d02c24b75605defa0cbbbca9adfcbae038ba61ad5b",
    "blockNumber": int(block.group(1)) if block else None,
    "farm": "0x5d39C4e27d9eaa421ADb37D8860c9ece771671e2",
    "pair": "0x2ABf1CF836B321B8e77Ba1C937b6de2536c4e87e",
    "attackingContract": events[141]["indexed"]["from"],
    "rawAmounts": {key: str(value) for key, value in raw_amounts.items()},
    "humanAmounts": {key: str(Decimal(value) / Decimal(10**18)) for key, value in raw_amounts.items()},
    "inferredSpawnRate": str(inferred_rate),
    "checks": "Both attacker swaps, the Farm swap, the two SEAL mints and final pool reserves agree exactly with source integer arithmetic and historical event values.",
    "limits": [
        "The inferred rate is event-consistent; historical storage was not read.",
        "The no-trade comparison uses the same inferred rate and reconstructed pre-trade reserves; it is arithmetic, not EVM replay.",
        "The net SEAL figure is this pool's round trip before gas and funding costs, not the entire transaction's net profit.",
    ],
    "attackReplayed": False,
}
(BASE / "snx-arithmetic-verification.json").write_text(json.dumps(verification, ensure_ascii=False, indent=2) + "\n")

source_records = {}
for path in sorted((BASE / "retrieval").glob("*-sourcify.json")):
    data = json.loads(path.read_text())
    label = path.stem.removesuffix("-sourcify")
    source_records[label] = {
        "address": data["address"],
        "contractName": data["compilation"]["name"],
        "compilerVersion": data["compilation"]["compilerVersion"],
        "runtimeMatch": data["runtimeMatch"],
        "creationMatch": data["creationMatch"],
        "runtimeTransformations": data["runtimeBytecode"]["transformations"],
        "sourceFiles": [],
    }
    for filename, source in data["sources"].items():
        source_path = BASE / "sources" / label / filename
        assert source_path.read_bytes() == source["content"].encode()
        source_records[label]["sourceFiles"].append({
            "path": str(source_path.relative_to(ROOT)),
            "sha256": hashlib.sha256(source_path.read_bytes()).hexdigest(),
        })

farms = [
    contract_declaration((BASE / "sources" / label / "Farm.sol").read_text(), "Farm")
    for label, record in source_records.items() if record["contractName"] == "Farm"
]
assert len(farms) == 5 and len(set(farms)) == 1
frozen_dir = ROOT / "datasets/DeFiHackLabsCVEs/eth@0x89cce324de3f212b39d090375b3732a19ec54d30"
assert contract_declaration((frozen_dir / "source_code/MainContractFlattened.sol").read_text(), "Farm") == farms[0]
for filename, digest in json.loads((BASE / "frozen-file-hashes.json").read_text()).items():
    assert hashlib.sha256((ROOT / filename).read_bytes()).hexdigest() == digest

for label, folder in [("candidate-vote-token", "89cce324"), ("farm-5d39c4e2", "5d39c4e2"), ("seal-token", "33c2da7f")]:
    destination = SUPPLEMENTAL / folder
    destination.mkdir(parents=True, exist_ok=True)
    for path in (BASE / "sources" / label).iterdir():
        shutil.copyfile(path, destination / path.name)

provenance = {
    "date": "2026-10-22",
    "candidateKey": "DeFiHackLabsCVEs/eth@0x89cce324de3f212b39d090375b3732a19ec54d30#entry-01",
    "candidateRuntimeContract": "SealVoteToken",
    "actualFunction": "Farm.breed()",
    "representativeActualFarm": verification["farm"],
    "sourceRecords": source_records,
    "allFiveFarmDeclarationsIdentical": True,
    "frozenFarmDeclarationMatchesActual": True,
    "officialSpecification": "spec/spec-provenance.json",
    "attackArithmeticEvidence": "snx-arithmetic-verification.json",
    "websiteModified": False,
    "frozenDatasetModified": False,
    "attackReplayed": False,
    "limits": [
        "No complete execution trace or EVM replay was performed; the event sequence agrees with verified Farm.breed behavior.",
        "The official pre-attack whitepaper expressly permits anyone to trigger the rebase; public visibility alone is not evidence of missing caller authorization.",
        "The cited historical evidence concerns arbitrage, not a demonstrated governance voting attack.",
        "A source-verification match can allow CBOR metadata transformations; it is not a claim of raw metadata byte equality.",
    ],
}
(BASE / "provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n")
(SUPPLEMENTAL / "provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n")
manifest = {
    str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
    for parent in [BASE / "sources", BASE / "retrieval", SUPPLEMENTAL]
    for path in parent.rglob("*") if path.is_file()
}
(BASE / "sha256-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"allPassed": True, "blockNumber": verification["blockNumber"], "humanAmounts": verification["humanAmounts"], "verifiedSourceRecords": len(source_records), "websiteModified": False}, ensure_ascii=False, indent=2))
