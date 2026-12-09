"""Collect read-only source and configuration provenance at fixed historical blocks."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def fetch(url, body=None):
    try:
        req = Request(url, data=json.dumps(body).encode() if body else None,
                      headers={"User-Agent": "Scanner-research/1", "Content-Type": "application/json"})
        with urlopen(req, timeout=16) as response:
            raw = response.read(8_000_001)
            if len(raw) > 8_000_000:
                return {"status":response.status,"error":"归档响应超过大小限制"}
            return {"status": response.status, "body_sha256": sha256(raw).hexdigest(), "body": raw.decode()}
    except HTTPError as e:
        return {"status": e.code, "error": str(e.reason)}
    except (TimeoutError, URLError, OSError) as e:
        return {"status": None, "error": str(e)}


CASES = {
    "novo": (56, 18_225_002, "0x6Fb2020C236BBD5a7DDEb07E14c9298642253333", "7460f248"),
    "alp": (56, 36_727_073, "0xD188492217F09D18f2B0ecE3F8948015981e961a", "44d00f82"),
    "dodo": (1, 12_000_000, "0x051ebd717311350f1684f89335bed4abd083a2b6", "f6b06e70"),
}
RPC = {56: ["https://bsc-rpc.publicnode.com", "https://bsc-dataseed.bnbchain.org", "https://bsc-mainnet.public.blastapi.io"],
       1: ["https://ethereum-rpc.publicnode.com", "https://eth.drpc.org"]}
IMPL = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"


def observe(job):
    case, url = job
    chain, block, host, method = CASES[case]
    def rpc(method, params):
        result = fetch(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        body = result.pop("body", None)
        if body:
            try:
                data = json.loads(body)
                result.update({k: data[k] for k in ("result", "error") if k in data})
            except ValueError:
                result["error"] = "Non-JSON response"
        return result
    header = rpc("eth_getBlockByNumber", [hex(block), False])
    header_data = header.get("result") or {}
    header["result"] = {k: header_data[k] for k in ("number", "hash", "timestamp") if k in header_data}
    actual_chain = rpc("eth_chainId", [])
    record = dict(chain=chain, block=block, host=host, selector=method, endpoint=url, header=header, chain_id=actual_chain)
    if header["result"].get("number") == hex(block) and actual_chain.get("result") == hex(chain):
        record["getter"] = rpc("eth_call", [{"to": host, "data": "0x" + method}, hex(block)])
        record["proxy_implementation"] = rpc("eth_getStorageAt", [host, IMPL, hex(block)])
        after = rpc("eth_getBlockByNumber", [hex(block), False]).get("result") or {}
        if after.get("hash") != header["result"]["hash"]:
            raise ValueError("历史区块哈希不一致")
    return record


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    dest.mkdir()
    address = "0x2e599883715d2f92468fa5ae3f9aab4e930e3ac7"
    cid = "QmWnTtXcP3zgXypM4WaGHWLwxUQaKYe5rE2NC2MJCDQghV"
    urls = [f"https://sourcify.dev/server/v2/contract/56/{address}?fields=metadata,sources",
            f"https://repo.sourcify.dev/contracts/full_match/56/{address}/metadata.json",
            f"https://repo.sourcify.dev/contracts/partial_match/56/{address}/metadata.json",
            "https://ipfs.io/ipfs/" + cid, "https://dweb.link/ipfs/" + cid,
            "https://gateway.pinata.cloud/ipfs/" + cid, "https://bscscan.com/address/" + address + "#code"]
    jobs = [(case, endpoint) for case, (chain, *_) in CASES.items() for endpoint in RPC[chain]]
    with ThreadPoolExecutor(max_workers=16) as workers:
        requests = {url: workers.submit(fetch, url) for url in urls}
        queries = list(workers.map(observe, jobs))
        (dest / "historical.json").write_text(json.dumps(queries, indent=2) + "\n")
        for i, (url, task) in enumerate(requests.items()):
            data = task.result()
            (dest / f"source-{i}.json").write_text(json.dumps(dict(url=url, **data)) + "\n")
    print(len(queries), "历史配置来源", len(requests), "源码或元数据来源")
