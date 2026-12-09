"""Repeat fixed archival reads independently and keep errors as acquisition evidence."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

from archive_lookup import fetch

ROOT = Path(sys.argv[1])
ROOT.mkdir()
NFT = "0x91638e4862fec7cdfdb5502b4936f0e6335e2dc8"
LAND = "0x2e599883715d2f92468fa5ae3f9aab4e930e3ac7"
BLOCK = hex(18_225_002)
CID = "QmWnTtXcP3zgXypM4WaGHWLwxUQaKYe5rE2NC2MJCDQghV"


def run(item):
    key, url, method, params = item
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params} if method else None
    raw = fetch(url, body)
    (ROOT / (key + ".json")).write_text(json.dumps(dict(url=url, request=body, **raw)) + "\n")


jobs = []
for i, endpoint in enumerate(("https://bsc-mainnet.public.blastapi.io", "https://bsc.drpc.org",
                             "https://bsc-rpc.publicnode.com", "https://1rpc.io/bnb")):
    for method, params in [("eth_getCode", [NFT, BLOCK]), ("eth_getProof", [NFT, [], BLOCK]),
                           ("eth_getBlockByNumber", [BLOCK, False]), ("eth_chainId", [])]:
        jobs.append((f"novo-{i}-{method}", endpoint, method, params))
for i, url in enumerate((f"https://gateway.ipfs.io/ipfs/{CID}", f"https://w3s.link/ipfs/{CID}",
                         f"https://trustless-gateway.link/ipfs/{CID}", f"https://4everland.io/ipfs/{CID}",
                         "https://bsc.blockscout.com/api/v2/smart-contracts/" + LAND,
                         f"https://api.routescan.io/v2/network/mainnet/evm/56/etherscan/api?module=contract&action=getsourcecode&address={LAND}")):
    jobs.append((f"land-{i}", url, None, None))
with ThreadPoolExecutor(max_workers=6) as workers:
    list(workers.map(run, jobs))
