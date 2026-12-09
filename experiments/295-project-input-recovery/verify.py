"""Verify frozen project inputs and compare the original Scanner entry points after scanning."""
import argparse
import gzip
import json
from pathlib import Path
import re
import tarfile
from tempfile import TemporaryDirectory

from historical import CASES, HERE, NAMES, PROJECTS, ROOT, unpack, verify_member
from inputs import canonical, digest, read, save
from project_inputs import registered_input, run

RUNS = {"aug":("formal-c4-pooltogether-august","A2,B1"),"july":("formal-c4-pooltogether-july","B1"),
        "wallet":("wallet-v1.explorer","B1"),"vader":("formal-c4-vader-2021-04-production-v2","C2"),
        "novo":("novo-historical","B1,B2,B3"),"alp":("alp-historical","B1,B3"),"dodo":("dodo-historical","B1,B2")}


def read_runs(root):
    reports = {}
    for name in RUNS:
        path = root / name
        profiles = {}
        for f in sorted(path.rglob("report.json*")):
            profiles[f.relative_to(path).as_posix().removesuffix(".gz")] = (
                json.loads(gzip.decompress(f.read_bytes())) if f.suffix == ".gz" else read(f))
        if not profiles:
            raise ValueError(f"缺少回执 {name}")
        reports[name] = profiles
    return reports


def score(reports):
    targets = read(HERE.parent / "289-target-static-recovery/audit.json")["roots"]
    roots = {group: [("115","A2"),("116","B1")] if group=="aug" else [] for group in RUNS}
    roots.update(july=[("116","B1")], wallet=[("169","B1")], novo=[("29",k) for k in ("B1","B2","B3")],
                 vader=[("vader-h14/H-19","C2")])
    for case in ("dodo","alp"):
        root, = (k for k in targets if k.startswith(CASES[case]+"/"))
        roots[case] = [(root,k) for k in targets[root]["target"]["detectors"]]
    results = {}
    for key, profiles in reports.items():
        bundle = registered_input(RUNS[key][0])
        meta = read(bundle / "provenance.json")
        checked = []
        for i,(filename,r) in enumerate(profiles.items()):
            if r["run_config"]["mode"]!="static_only" or r["run_config"]["source_selection"]["sha256"]!=meta["scope_sha256"]:
                raise ValueError(f"扫描范围或运行模式不同 {key}")
            actual = {f["path"]:(f["role"],f["sha256"]) for f in r["sources"]}
            if actual != {p:(s["role"],s["sha256"]) for p,s in meta["sources"].items()}:
                raise ValueError(f"扫描源码或角色不同 {key}")
            profile = meta.get("profiles",[])[i] if len(profiles)>1 else None
            if profile and (profile["compiler"]!=r["compiler"].split("+")[0] or filename!=f"profile-{i+1}/report.json"):
                raise ValueError("回执编译版本不符")
            for root,k in roots[key]:
                target = targets[root]["target"] if root in targets else {"host":"Vault","entries":["harvest"]}
                stage = r["detectors"][k]
                for item in stage["items"]:
                    if item["contract"]!=target["host"] or item["entry"].split("(")[0] not in target["entries"]:
                        continue
                    src = meta["sources"][item["path"]]
                    if src["role"]!="production" or item["status"]!="static_candidate":
                        raise ValueError("登记的候选不在原生产范围")
                    if profile and not any(s["production"] and s["build"] in profile["builds"] for s in src["origins"]):
                        continue
                    checked.append(dict(root=root,detector=k,contract=item["contract"],entry=item["entry"],line=item["line"],
                                        path=item["path"],report=filename,compiler=r["compiler"]))
        results[key] = {"scope_sha256":meta["scope_sha256"],"production":sum(s["role"]=="production" for s in meta["sources"].values()),
                        "dependencies":sum(s["role"]=="dependency" for s in meta["sources"].values()),
                        "registered_entries":checked}
    return results


def prize_mapping():
    original=ROOT/"datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol"
    def excerpt(txt):
        match = re.search(r"\bfunction setDrawManager\([^)]*\)[^{]*\{",txt)
        if not match: raise ValueError("缺少登记方法")
        level=1
        for i in range(match.end(),len(txt)):
            level += (txt[i]=="{")-(txt[i]=="}")
            if level==0:
                body=txt[match.start():i+1].replace("\r\n","\n")
                return digest(body.encode()),bool(re.search(r"\bdrawManager\s*=\s*params\.drawManager\s*;",txt[:match.start()]))
        raise ValueError("不完整的方法体")
    signature=excerpt(original.read_text())
    if not signature[1]: raise ValueError("登记源码没有对应的构造赋值")
    rows={}
    for period in ["july","august"]:
        folder=PROJECTS/("pooltogether-"+period)
        sources=json.loads(gzip.decompress((folder/"sources.json.gz").read_bytes()))
        meta=read(folder/"provenance.json")
        hits={p:s for p,s in sources.items() if p.endswith("/PrizePool.sol")}
        if not hits or any(excerpt(s)!=signature for s in hits.values()):
            raise ValueError(f"{period} 与登记的相关实现不一致")
        rows[period]=[{"path":p,**{k:meta["sources"][p][k] for k in ("role","pin","sha256")}} for p in sorted(hits)]
    return {"setter_sha256":signature[0], "registered_source_sha256":digest(original.read_bytes()),"builds":rows}


def land_provenance():
    folder = ROOT / "datasets/test_cases/landnft-v1/description/assets/reconstruction/r3"
    raw = bytes.fromhex((folder / "original-runtime.hex").read_text().strip().removeprefix("0x"))
    registered = read(folder / "runtime-binding.json")["runtime"]
    if len(raw) != registered["bytes"] or digest(raw) != registered["sha256"]:
        raise ValueError("LAND 原始 runtime 指纹不符")
    size = int.from_bytes(raw[-2:], "big")
    trailer = raw[-2-size:-2]
    # solc's two-entry CBOR map: ipfs contains a 34-byte sha2-256 multihash, solc a 3-byte version.
    prefix = bytes.fromhex("a264697066735822")
    if (len(trailer) != 51 or not trailer.startswith(prefix + b"\x12\x20")
            or trailer[42:48] != bytes.fromhex("64736f6c6343")):
        raise ValueError("LAND runtime 元数据格式不符")
    value = int.from_bytes(trailer[8:42],"big")
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    cid = ""
    while value:
        value, digit = divmod(value,58)
        cid = alphabet[digit] + cid
    receipts = unpack("land-source-queries",HERE/"archive")
    if not any(r["url"].endswith("/ipfs/"+cid) for r in receipts):
        raise ValueError("未查询该部署的元数据 CID")
    return dict(runtime_sha256=registered["sha256"], runtime_bytes=len(raw), metadata_cid=cid,
                compiler=".".join(str(n) for n in trailer[-3:]), status="original_solidity_unavailable")


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--rerun",action="store_true")
    args=cli.parse_args()
    manifest=read(HERE/"manifest.json")
    for filename,expected in manifest["files_sha256"].items():
        if digest((ROOT/filename).read_bytes())!=expected: raise ValueError(filename)
    for release in ("previous_scanner", "scanner"):
        archive = HERE / ("scanner-" + manifest[release] + ".tar.gz")
        with tarfile.open(archive, "r:gz") as snapshot_archive:
            code = {f.name.removeprefix("scanner/"):digest(snapshot_archive.extractfile(f).read())
                    for f in snapshot_archive.getmembers() if f.isfile()}
        if digest(canonical(code)) != manifest[release + "_sha256"]:
            raise ValueError(f"Scanner {manifest[release]} 的源码指纹不符")
    results=read(HERE/"results.json")
    sources=read_runs(HERE/"reports")
    if (score(sources)!=results["projects"] or prize_mapping()!=results["prize_pool"] or land_provenance()!=results["land"]
        or {r["implementation_sha256"] for v in sources.values() for r in v.values()}!={manifest["scanner_sha256"]}):
        raise ValueError("冻结结果不符")
    for key,name in NAMES.items():
        _,summary=verify_member(key,HERE/"archive")
        if summary!=read(PROJECTS/"members"/name/"provenance.json")["origin"]: raise ValueError(key)
    from case_storage import snapshot
    for key,case in CASES.items():
        stored=ROOT/"datasets/test_cases"/case/"description/assets/storage-snapshots/project-addresses-r1.json"
        if snapshot(key,HERE/"archive"/(key+"-storage.json.gz"))!=read(stored): raise ValueError(key)
    stages=read(HERE/"relay-stages.json")
    if {k:[r["stage"] for r in v["rows"]] for k,v in stages.items()}!={
            "original_scope":["no_address_relation"],"ablation_without_remote_relayer":["review"],"registered_component":["review"]}:
        raise ValueError("A2 对照结论不符")
    if args.rerun:
        from relay import compare
        if compare()!=read(HERE/"relay-stages.json"): raise ValueError("A2 阶段不同")
        with TemporaryDirectory() as tmp:
            work=Path(tmp)
            for group,(project,detectors) in RUNS.items():
                run(project,work/group,detectors)
            current=read_runs(work)
            if (score(current)!=results["projects"]
                or {r["implementation_sha256"] for v in current.values() for r in v.values()}!={manifest["scanner_sha256"]}):
                raise ValueError("静态复测不同")
    print("通过七项项目输入、五份历史部署源码、两次审计的源码映射和静态候选核对。")
