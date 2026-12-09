"""Collect public verification records for a previously observed historical binding."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re

from archive_lookup import IMPL, fetch


def capture(chain, block, address, endpoint, dest):
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", address):
        raise ValueError("无效地址")
    dest.mkdir()
    def rpc(method, params):
        return fetch(endpoint, {"jsonrpc": "2.0", "method": method, "params": params, "id": 1})

    def required(method, params):
        reply = rpc(method, params)
        data = json.loads(reply.get("body") or "{}")
        if data.get("result") is None:
            raise ValueError(f"{endpoint} 的 {method} 未返回值：{data.get('error') or reply.get('error')}")
        return data["result"]

    def header():
        value = required("eth_getBlockByNumber", [hex(block), False])
        if int(value["number"], 16) != block:
            raise ValueError("区块高度不符")
        return value["hash"]

    fingerprint = header()
    if int(required("eth_chainId", []), 16) != chain:
        raise ValueError("链 ID 不符")
    host = "eth" if chain == 1 else "bsc"
    urls = {
        "sourcify": f"https://sourcify.dev/server/v2/contract/{chain}/{address}?fields=all",
        "blockscout": f"https://{host}.blockscout.com/api/v2/smart-contracts/{address}",
        "routescan": f"https://api.routescan.io/v2/network/mainnet/evm/{chain}/etherscan/api?module=contract&action=getsourcecode&address={address}",
    }
    with ThreadPoolExecutor(max_workers=5) as workers:
        remote = {k: workers.submit(fetch, url) for k, url in urls.items()}
        bytecode = workers.submit(rpc, "eth_getCode", [address, hex(block)])
        impl = workers.submit(rpc, "eth_getStorageAt", [address, IMPL, hex(block)])
        proof = workers.submit(rpc, "eth_getProof", [address, [], hex(block)])
        for key, job in remote.items():
            (dest / (key + ".json")).write_text(json.dumps(dict(url=urls[key], **job.result())) + "\n")
        data = dict(chain=chain, block=block, block_hash=fingerprint, address=address.lower(), endpoint=endpoint,
                    runtime=bytecode.result(), implementation_slot=impl.result(), account_proof=proof.result())
        if fingerprint != header():
            raise ValueError("取证时区块哈希变化")
        (dest / "chain.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("chain", type=int)
    cli.add_argument("block", type=int)
    cli.add_argument("address")
    cli.add_argument("endpoint")
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    capture(args.chain, args.block, args.address, args.endpoint, args.output)
