"""Read-only BSC provenance queries for the GYM Bank/SinglePool flow."""
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RPC = "https://bsc-rpc.publicnode.com"
POOL = "0xa8987285e100a8b557f06a7889f79e0064b359f2"
ATTACK_BLOCK = hex(18_501_049)

def rpc(method, params):
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        response = subprocess.run(["curl", "--max-time", "25", "-sS", RPC, "-H", "Content-Type: application/json", "--data-binary", "@-"], input=json.dumps(payload), text=True, capture_output=True, check=True)
        result = json.loads(response.stdout)
    except Exception as exc:
        result = {"transportError": str(exc)}
    return {"method": method, "params": params, "response": result}

def main():
    signatures = ["vaultContractAddress()", "farmingContractAddress()", "tokenAddress()", "owner()", "depositFromOtherContract(uint256,uint8,bool,address)"]
    hashes = list(ThreadPoolExecutor(max_workers=5).map(lambda s: rpc("web3_sha3", ["0x" + s.encode().hex()]), signatures))
    selectors = {s: r["response"].get("result", "")[:10] for s, r in zip(signatures, hashes)}
    jobs = []
    for block in [ATTACK_BLOCK, "latest"]:
        for sig in signatures[:4]:
            if selectors[sig]:
                jobs.append(("eth_call", [{"to": POOL, "data": selectors[sig]}, block]))
        jobs.append(("eth_getStorageAt", [POOL, "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc", block]))
    results = list(ThreadPoolExecutor(max_workers=5).map(lambda job: rpc(*job), jobs))
    artifact = {"endpoint": RPC, "pool": POOL, "attackBlock": 18_501_049, "selectors": selectors, "hashQueries": hashes, "queries": results}
    (ROOT / "pool-config-rpc.json").write_text(json.dumps(artifact, indent=2) + "\n")
    print(json.dumps({"selectors": selectors, "queries": results}, indent=2))

if __name__ == "__main__":
    main()
