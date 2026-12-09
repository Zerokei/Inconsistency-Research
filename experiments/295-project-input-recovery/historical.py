"""Verify frozen historical reads and build project members using the original compiler."""
import argparse
import gzip
import json
from pathlib import Path
import subprocess
from inputs import HERE, ROOT, bundle, canonical, deployment_build, digest, installed_compiler, read, save

PROJECTS = ROOT / "datasets/scanner_inputs/r405/projects"
CASES = {
    "novo": "dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report",
    "alp": "dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report",
    "dodo": "dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report",
}
NAMES = {"novo":"novo-proxy", "novo-impl":"novo-nft", "alp":"apollo-proxy",
         "alp-impl":"apollo-vault", "dodo":"dodo-fee-model"}
HOST = {"novo":"0x6fb2020c236bbd5a7ddeB07e14c9298642253333".lower(),
        "alp":"0xd188492217f09d18f2b0ece3f8948015981e961a", "dodo":"0x051ebd717311350f1684f89335bed4abd083a2b6"}


def capture(raw, dest):
    dest.mkdir()
    def store(path, value):
        (dest / (path + ".json.gz")).write_bytes(gzip.compress(canonical(value), mtime=0))
    store("bindings", read(raw / "history-first/historical.json"))
    store("land-source-queries", [read(f) for f in sorted((raw / "history-first").glob("source-*.json"))]
          + [read(f) for f in sorted((raw / "history-crosscheck").glob("land-*.json"))])
    store("novo-crosscheck", {f.stem: read(f) for f in sorted((raw / "history-crosscheck").glob("novo-*.json"))})
    for key in NAMES:
        path = raw / ("source-" + key)
        for filename in ("sourcify", "chain"):
            store(key + "-" + filename, read(path / (filename + ".json")))


def unpack(key, archive):
    return json.loads(gzip.decompress((archive / (key + ".json.gz")).read_bytes()))


def result(receipt):
    body = receipt.get("body", "")
    if body and receipt["body_sha256"] != digest(body.encode()):
        raise ValueError("归档服务响应指纹不符")
    return json.loads(body).get("result") if body else None


def address(word):
    if len(word) != 66 or word[:26] != "0x" + "0" * 24:
        raise ValueError("无效地址结果")
    return "0x" + word[-40:].lower()


def binding(key, archive):
    rows = [r for r in unpack("bindings", archive) if r["host"].lower() == HOST[key]]
    valid = [r for r in rows if r.get("getter", {}).get("result")]
    row = valid[0]
    hdr = row["header"]["result"]
    if (row["chain_id"].get("result") != hex(row["chain"]) or hdr["number"] != hex(row["block"])
            or any(h["hash"] != hdr["hash"] for r in rows if (h := r["header"].get("result", {})).get("hash"))
            or len({r["getter"]["result"] for r in valid}) != 1):
        raise ValueError("归档节点的链、区块或实例指向有分歧")
    value = row["getter"]["result"]
    if key == "alp":
        if len(value) != 194 or int(value[2:66],16) != 32 or int(value[66:130],16) != 1:
            raise ValueError("无法从 getter 确认单个 Vault 实例")
        value = "0x" + value[130:]
    return dict(chain_id=row["chain"], block_number=row["block"], block_hash=hdr["hash"],
                host=HOST[key], selector=row["selector"], getter_result=row["getter"]["result"], related=address(value),
                host_implementation_slot=row["proxy_implementation"].get("result"), endpoint=row["endpoint"])


def verify_member(key, archive):
    project = key.split("-")[0]
    link = binding(project, archive)
    chain = unpack(key + "-chain", archive)
    expected = link["related"]
    if key.endswith("-impl"):
        parent = unpack(project + "-chain", archive)
        expected = address(result(parent["implementation_slot"]))
    if (chain["address"] != expected or chain["chain"] != link["chain_id"] or chain["block"] != link["block_number"]
            or chain["block_hash"] != link["block_hash"]):
        raise ValueError("实现记录与登记的历史链、区块或地址不符")
    code = result(chain["runtime"])
    if not code and project == "novo":
        cross = unpack("novo-crosscheck", archive)
        for name, receipt in cross.items():
            if not name.endswith("eth_getCode") or receipt["request"]["params"] != [expected, hex(chain["block"])]:
                continue
            prefix = name.removesuffix("eth_getCode")
            chain_id = cross[prefix + "eth_chainId"]
            if receipt["url"] == chain_id["url"] and result(chain_id) == hex(chain["chain"]):
                code = result(receipt)
                if code:
                    break
    response = unpack(key + "-sourcify", archive)
    if response.get("status") != 200 or digest(response["body"].encode()) != response["body_sha256"]:
        raise ValueError("源码验证回执缺失或损坏")
    record = json.loads(response["body"])
    if (record["address"].lower() != expected or int(record["chainId"]) != chain["chain"]
            or int(record["deployment"]["blockNumber"]) > chain["block"]
            or record["runtimeMatch"] not in {"match","exact_match"}):
        raise ValueError("源码版本与历史部署记录不符")
    version = record["compilation"]["compilerVersion"].split("+")[0]
    p = subprocess.run(["node", HERE / "verify_runtime.cjs", installed_compiler(version)],
                       input=json.dumps(dict(record=record, historicalCode=code, historicalCodeHash=None)),
                       text=True, capture_output=True)
    if p.returncode:
        raise ValueError(p.stderr[-1500:])
    summary = json.loads(p.stdout)
    summary.update(address=expected, chain=chain["chain"], block=chain["block"], block_hash=chain["block_hash"],
                   source_url=response["url"], source_response_sha256=response["body_sha256"])
    return record, summary


def freeze_member(key, archive, destination):
    record, summary = verify_member(key, archive)
    name, unit = summary["name"], summary["unit"]
    files = {p: v["content"] for p, v in record["sources"].items()}
    settings = record["stdJsonInput"]["settings"]
    scope, config = deployment_build(files, unit, name, summary["version"], settings, record["abi"])
    bundle(destination, files, scope, config, summary["version"].split("+")[0],
           {p: {"keccak256":record["metadata"]["sources"][p]["keccak256"]} for p in files}, summary)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    sub = cli.add_subparsers(dest="action", required=True)
    one = sub.add_parser("capture")
    one.add_argument("raw", type=Path)
    one.add_argument("dest", type=Path)
    one = sub.add_parser("freeze")
    one.add_argument("key", choices=NAMES)
    one.add_argument("dest", type=Path)
    args = cli.parse_args()
    if args.action == "capture":
        capture(args.raw, args.dest)
    else:
        freeze_member(args.key, HERE / "archive", args.dest)
