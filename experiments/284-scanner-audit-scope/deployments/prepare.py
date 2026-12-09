"""Recover independently scoped historical builds from local deployment archives."""
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import json
from pathlib import Path
import posixpath
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXPERIMENT = HERE.parent
ROOT = EXPERIMENT.parents[1]
INTAKE = EXPERIMENT.parent / "282-scanner-source-intake"
sys.path.insert(0, str(INTAKE))
sys.path.insert(0, str(ROOT / "Scanner"))
from pack import AUX_NAME, STORE, atomically, declarations, digest, read_blob, unit_name, write_json
from scanner.source import auxiliary_source, imports, load_audit_scope, read_project
from source_target_scope import sections

R405 = EXPERIMENT.parent / "281-scanner-source-readiness"
EXPLORER_TREE = "1f4e981c325a27283d28a96027b953b49e83ce10"
EXPLORER_ROOT = "datasets/raw/2021-2024/DeFiHackLabsCVEs"
DEFAULT_GAP = "本地仅存登记组件或展平副本，缺将原始源码和编译目标绑定到独立历史部署的中性档案。"
EVENT_GAPS = {
    "deltaprime-2024-11-reward": "已验 TraderJoe facet；历史 diamond 的完整 facet 路由及绑定未核实。",
    "secured-finance-2026-09-orderbook": "官方 1.5.0 发行版有部署工件；逐市场的事发代理、实现与注册索引缺历史绑定。",
    "uncx-vesting-v2-2026-10": "Ethereum 与 Base 构建已核实；其他链的同时间部署无完整且同版本的源码绑定。",
}
FORMAL_GAPS = {
    "landnft-v1": "事发 runtime 可定位；本地缺匹配的原始 Solidity，重建样本保留为组件证据。",
    "dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report": "Carrot Pool 的历史 runtime 有归档；原始 Solidity 与验证编译输入缺失。候选重建仍是组件证据。",
}


def document(path):
    raw = path.read_bytes()
    return gzip.decompress(raw) if path.suffix == ".gz" else raw


def load(path):
    return json.loads(document(path))


def member_ids():
    manifest = load(R405 / "manifest.json")["snapshots"]
    layers = {}
    for layer, name in (("test_cases", "datasets/manifest.json"),
                        ("pending_review", "datasets/pending_review/manifest.json")):
        snapshot = manifest[name]
        raw = document(R405 / snapshot["snapshot"])
        if digest(raw) != snapshot["sha256"]:
            raise ValueError("Frozen registry bytes differ")
        layers[layer] = json.loads(raw)["cases"]
    test = {r["case_id"]: r["audit"] for r in layers["test_cases"]
            if Path(r["directory"]).parent.name == "test_cases" and r["dataset"] != "Code4rena"}
    pending = {r["case_id"] for r in layers["pending_review"]
               if load(ROOT / r["directory"] / "description/assets/source-records.json")["records"]["source_id"].startswith("dhl/")}
    return test, pending


def historic_receipt(path):
    raw = document(path)
    archive = json.loads(raw)
    meta = archive["metadata"]
    meta = json.loads(meta) if isinstance(meta, str) else meta
    targets = meta["settings"].get("compilationTarget", {})
    if len(targets) != 1:
        raise ValueError("Archive lacks a single compilation target")
    original, contract = next(iter(targets.items()))
    if "chainId" in archive:
        if archive.get("runtimeMatch") not in {"match", "exact_match"}:
            raise ValueError("Incomplete historical runtime verification")
        if archive.get("compilation", {}).get("name") != contract:
            raise ValueError("Compiler target and verification identity differ")
        block = (archive.get("deployment") or {}).get("blockNumber") or "未归档"
        identity = f"Sourcify #{archive['matchId']}，链 {archive['chainId']}，部署区块 {block}，runtime {archive['runtimeMatch']}"
    else:
        if not (archive.get("address") and archive.get("transactionHash") and archive.get("receipt", {}).get("blockNumber")):
            raise ValueError("Release lacks a deployment receipt")
        identity = f"官方部署工件，发行 1.5.0，Ethereum，部署区块 {archive['receipt']['blockNumber']}"
    return raw, archive, meta, (normalize(original), contract), identity


def normalize(path):
    return unit_name(posixpath.normpath(path.lstrip("/")))


def historical_settings(meta):
    originals = meta["settings"]
    settings = {key: originals[key] for key in ("optimizer", "viaIR", "evmVersion") if key in originals}
    libraries = originals.get("libraries", {})
    if libraries:
        settings["libraries"] = {}
        for key, address in libraries.items():
            unit, lib = key.rsplit(":", 1)
            settings["libraries"].setdefault(normalize(unit), {})[lib] = address
    remappings = [rule.removeprefix(":") for rule in originals.get("remappings", [])]
    remappings.extend(f"{unit}={normalize(unit)}" for unit in meta["sources"] if "//" in unit)
    return settings, remappings


def bundled_sources(doc, archive, meta):
    historical = {normalize(name): details for name, details in meta["sources"].items()}
    embedded = {normalize(name): value["content"].encode()
                for name, value in (archive.get("sources") or archive.get("stdJsonInput", {}).get("sources", {})).items()
                if isinstance(value.get("content"), str)}
    if doc:
        sources = {name: read_blob(sha) for name, sha in doc["sources"].items()}
    elif set(embedded) == set(historical):
        sources = embedded
    else:
        raise ValueError("Archive does not contain the verified source closure")
    if set(historical) != set(sources):
        raise ValueError("Source set differs from verified compilation metadata")
    if any(sources.get(name) != content for name, content in embedded.items()):
        raise ValueError("Source bytes differ from archived files")
    return sources, {name: details["keccak256"].lower() for name, details in historical.items()}


def mask_other_sections(raw, inventory, contract):
    sha = digest(raw)
    marked = sections(raw)
    excluded = []
    for row in marked:
        declarations = [node for node in inventory if row["start_line"] <= node["start_line"] <= row["end_line"]]
        if any(node["end_line"] > row["end_line"] for node in declarations):
            raise ValueError("A contract crosses an original source-section boundary")
        names = [node["name"] for node in declarations]
        if contract in names:
            if auxiliary_source(Path(row["original_path"].replace("\\", "/"))):
                raise ValueError("Deployment target is in a test/helper source section")
        else:
            excluded.append({**row, "sha256": sha, "section_sha256": row["sha256"], "contracts": names})
    for node in inventory:
        if node["name"] == contract or any(r["start_line"] <= node["start_line"] <= node["end_line"] <= r["end_line"] for r in excluded):
            continue
        excluded.append({"start_line": node["start_line"], "end_line": node["end_line"],
                         "sha256": sha, "contracts": [node["name"]]})
    target, = [n for n in inventory if n["name"] == contract]
    if any(r["start_line"] <= target["end_line"] and r["end_line"] >= target["start_line"] for r in excluded):
        raise ValueError("Non-target declaration shares a source line with the deployment target")
    return sorted(excluded, key=lambda r: (r["start_line"], r["end_line"]))


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def explorer_source_units(archive, contract):
    contents = archive["SourceCode"]
    source = contents.lstrip()
    if not source.startswith("{"):
        return {contract + ".sol": contents.encode()}, {}
    document = json.loads(source[1:-1] if source.startswith("{{") and source.endswith("}}") else source)
    source_map = document.get("sources", document)
    by_path = {normalize(path): row["content"].encode() for path, row in source_map.items()}
    if len(by_path) != len(source_map):
        raise ValueError("Original compiler unit names collide after path normalization")
    return by_path, document.get("settings", {})


def import_closure(target, sources, remappings):
    selected = {}
    todo = [target]
    while todo:
        unit = todo.pop()
        if unit in selected:
            continue
        selected[unit] = sources[unit]
        for _, needed in imports(unit, sources[unit].decode(), remappings):
            if needed not in sources:
                raise ValueError(f"Verified source archive lacks imported unit {needed}")
            todo.append(needed)
    return selected


def export_explorer(case, label, archive_path):
    raw = git("show", f"{EXPLORER_TREE}:{archive_path}")
    archive = json.loads(raw)
    if not (isinstance(archive.get("SourceCode"), str) and archive.get("SourceCode") and archive.get("ContractName")):
        raise ValueError("No verified Solidity or target in the archived Explorer response")
    compiler = archive["CompilerVersion"].removeprefix("v")
    declared = archive["ContractName"].rsplit(":", 1)
    contract = declared[-1]
    if auxiliary_source(Path(contract + ".sol")) or AUX_NAME.search(contract):
        raise ValueError("Auxiliary declaration cannot serve as an independent deployment scope")
    sources, build = explorer_source_units(archive, contract)
    names = [name for name, code in sources.items() if declarations(code).get(contract, (None,))[0] == "contract"]
    if len(declared) == 2:
        names = [name for name in names if name == normalize(declared[0])]
    if len(names) != 1:
        raise ValueError("Verified Explorer target is not a unique production Solidity declaration")
    target = names[0]
    if auxiliary_source(Path(target)):
        raise ValueError("Explorer target is in a test/helper source file")
    settings = {key: build[key] for key in ("optimizer", "viaIR", "evmVersion", "libraries") if key in build}
    settings.setdefault("optimizer", {"enabled": archive["OptimizationUsed"] == "1", "runs": int(archive["Runs"])})
    if archive.get("EVMVersion", "Default").lower() != "default":
        settings.setdefault("evmVersion", archive["EVMVersion"])
    remappings = build.get("remappings", [])
    closure = import_closure(target, sources, remappings)
    abi = json.loads(archive["ABI"])
    if not isinstance(abi, list) or not abi:
        raise ValueError("No independently comparable ABI in the Explorer archive")
    cid = case.split("/", 1)[1]
    gap = FORMAL_GAPS.get(cid, "")
    if archive.get("Proxy") == "1":
        gap += "地址归档列出代理实现，但该 Explorer 回执未单独核实历史代理绑定。"
    scanner_compiler = "0.4.17" if compiler.startswith("0.4.10+") else None
    if scanner_compiler:
        gap += "原 solc 0.4.10 使用旧接口重编译并核对 ABI；Scanner 的 0.4.17 兼容入口无法解析原始汇编标签，类型分析不完整。"
    if case.endswith("dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report"):
        basis_note = "#48 使用 Explorer 原始 MorphToken.sol 字节，保留 CRLF；实验 283 使用数据集二次展平副本。"
    else:
        basis_note = ""
    basis = (f"固定 Git 树 {EXPLORER_TREE} 中按链和地址保存的 Explorer 验证响应 {archive_path}"
             f"（SHA-256 {digest(raw)}）；{target}:{contract}；solc {compiler}；"
             f"原始验证源码保留字节，重新编译核对 ABI；导入闭包 {len(closure)} 个源码单元。"
             f"范围限该地址目录绑定的历史编译目标。{basis_note}")
    return write_job(case, label, closure, settings, remappings, compiler, target, contract, basis, gap,
                     abi=abi, scanner_compiler=scanner_compiler)


def explorer_specs(formal):
    paths = git("ls-tree", "-r", "--name-only", EXPLORER_TREE, "--", EXPLORER_ROOT).decode().splitlines()
    configs = {Path(path).parents[1].name.lower(): path for path in paths if path.endswith("/source_code/config.json")}
    for cid, audit in sorted(formal.items()):
        path = configs.get(audit.rsplit("/", 1)[-1].lower())
        if path:
            yield f"test_cases/{cid}", "explorer", path


def export(case, label, archive_path, provenance=None, doc=None, gap=None):
    raw, archive, meta, (target, contract), identity = historic_receipt(archive_path)
    settings, remappings = historical_settings(meta)
    compiler = meta["compiler"]["version"]
    if provenance:
        if (provenance["metadata_sha256"] != digest(raw) or provenance["compiler"] != compiler
                or provenance["compilation_target"] != {target: contract}):
            raise ValueError("Local historical archive differs from its pinned identity")
    if auxiliary_source(Path(target)) or AUX_NAME.search(contract):
        raise ValueError("Auxiliary declaration cannot serve as an independent deployment scope")
    sources, keccak = bundled_sources(doc, archive, meta)
    if "chainId" in archive and not (archive.get("deployment") or {}).get("blockNumber"):
        gap = (gap or "") + "历史验证回执缺部署区块。"
    origin = provenance.get("metadata_url", "") if provenance else ""
    if not origin and "chainId" in archive:
        origin = f"https://sourcify.dev/server/v2/contract/{archive['chainId']}/{archive['address']}"
    basis = (f"{identity}；{target}:{contract}；solc {compiler}；原编译元数据的 {len(sources)} 份源码均核对 Keccak-256；"
             f"来源 {archive_path.relative_to(ROOT).as_posix()}（解压后 SHA-256 {digest(raw)}）"
             + (f"，{origin}" if origin else "") + "。范围限本部署的生产单元及可核实的编译依赖。")
    return write_job(case, label, sources, settings, remappings, compiler, target, contract, basis, gap, keccak=keccak)


def write_job(case, label, sources, settings, remappings, compiler, target, contract, basis, gap, *,
              keccak=None, abi=None, scanner_compiler=None):
    compiler = compiler.removeprefix("v")
    check = {"compiler": compiler, "settings": {**settings, "remappings": remappings}, "target": [target, contract],
             "sources": {name: data.decode() for name, data in sources.items()}, "keccak": keccak or {}, "abi": abi}
    verify = subprocess.run(["node", str(HERE / "verify.cjs")], input=json.dumps(check),
                            text=True, capture_output=True, timeout=150)
    if verify.returncode:
        raise ValueError(next((line for line in verify.stderr.splitlines() if "Error:" in line and len(line) < 400),
                              "无法以固定版本编译并核对历史声明"))
    inventory = json.loads(verify.stdout)
    scan_id = case.split("/", 1)[1] + "." + label
    folder = HERE / ".inputs" / scan_id
    project = folder / "project"
    for name, value in sources.items():
        atomically(project / name, value)
    config_path, scope_path, compiler_path = (folder / name for name in ("build.json", "scope.txt", "solc.cjs"))
    excluded = mask_other_sections(sources[target], inventory, contract)
    config = {"dependencies": sorted(set(sources) - {target}), "remappings": remappings, "compiler_settings": settings}
    if excluded:
        config["dependency_only_sections"] = {target: excluded}
    write_json(config_path, config)
    atomically(scope_path, (target + "\n").encode())
    version = scanner_compiler or compiler.split("+")[0]
    atomically(compiler_path, ("module.exports = require('../../../..' + '/282-scanner-source-intake/compiler.cjs')"
                               f".load({json.dumps(version)});\n").encode())
    _, actual, _, _ = read_project(project, config_path, load_audit_scope(scope_path))
    if ({row["path"]: row["sha256"] for row in actual} != {name: digest(data) for name, data in sources.items()}
            or [row["path"] for row in actual if row["role"] == "production"] != [target]):
        raise ValueError("Scanner file-scope readback differs from verified compilation closure")
    join = lambda p: p.relative_to(EXPERIMENT).as_posix()
    if gap:
        basis += gap
    return {"id": scan_id, "cases": [case], "project": join(project), "scope": join(scope_path),
            "build": join(config_path), "solc": join(compiler_path), "basis": basis,
            "scope_kind": "deployment", "complete": not gap, **({"gap": gap} if gap else {})}


def event_specs(pending):
    packages = load(STORE / "index.json")["packages"]
    for descriptor, entry in sorted(packages.items()):
        layer, case_id, _ = descriptor.split("/")
        if layer != "pending_review" or case_id not in pending:
            continue
        raw = (STORE / descriptor).read_bytes()
        if digest(raw) != entry["descriptor_sha256"]:
            raise ValueError(f"Source object descriptor differs: {descriptor}")
        doc = json.loads(raw)
        provenance = doc["provenance"]
        if (doc["case_id"], doc["layer"]) != (case_id, layer):
            raise ValueError(f"Unexpected case assignment: {descriptor}")
        if provenance["kind"] == "official_historical_release_compilation":
            release_name = Path(provenance["metadata_url"]).name.removesuffix(".json")
            path = HERE / "evidence" / f"secured-finance-{release_name}.json.gz"
        else:
            path = ROOT / provenance["frozen_metadata"]
        yield f"{layer}/{case_id}", doc["bundle_id"], path, provenance, doc, EVENT_GAPS.get(case_id)


def formal_specs(formal):
    path = HERE / "formal-evidence.json"
    if not path.exists():
        return
    for case_id, rows in load(path).items():
        if case_id not in formal:
            raise ValueError(f"Not a frozen formal deployment case: {case_id}")
        for row in rows:
            yield f"test_cases/{case_id}", row["label"], ROOT / row["archive"], None, None, row.get("gap")


def export_seller(case, label):
    base = ROOT / "datasets" / case / "description/assets"
    archive = base / "seller-etherscan.html"
    receipt = base / "seller-provenance.json"
    raw = archive.read_bytes()
    proof = load(receipt)
    if digest(raw) != proof["archivedPage"]["sha256"] or proof["verification"]["displayedStatus"] != "Exact Match":
        raise ValueError("Archived Etherscan source page no longer matches its verification record")
    literal = re.search(r"var editor_contractJsonData = ('[^\n\r]*')", raw.decode())
    if not literal:
        raise ValueError("Archived Explorer editor source is missing")
    editor_json = ast.literal_eval(literal[1].replace(r"\/", "/").replace(r"\`", "`"))
    embedded = {normalize(name): file["content"].encode() for name, file in json.loads(editor_json)["sources"].items()}
    row, = proof["sourceFiles"]
    target = row["originalPath"]
    if digest(embedded[target]) != row["sha256"]:
        raise ValueError("Archived Etherscan source bytes differ from the source inventory")
    settings = {"optimizer": {key: proof["optimizer"][key] for key in ("enabled", "runs")}}
    sources = import_closure(target, embedded, [])
    basis = (f"归档 Etherscan Exact Match（Ethereum {proof['address']}）；{target}:{proof['contract']}；"
             f"solc {proof['compiler']}；HTML SHA-256 {digest(raw)}，"
             f"保留原始验证源码字节。{receipt.relative_to(ROOT).as_posix()}。")
    gap = "历史关联记录有交易区块；该归档未保留同一交易的原始调用回执。"
    return write_job(case, label, sources, settings, [], proof["compiler"], target, proof["contract"], basis, gap)


def export_netm(case, label):
    source = "datasets/curated/content/supplemental-source/netm-e30/"
    raw = git("show", f"{EXPLORER_TREE}:{source}provenance.json")
    proof = json.loads(raw)
    row, = proof["sourceFiles"]
    target = row["originalPath"]
    data = git("show", f"{EXPLORER_TREE}:{source}{target}")
    if digest(data) != row["sha256"] or proof["runtimeMatch"] != "match" or not proof["runtimeExecutableExactMatch"]:
        raise ValueError("Original legacy deployment source attestation fails")
    basis = (f"固定 Git 树 {EXPLORER_TREE} 的 {source}provenance.json（SHA-256 {digest(raw)}）；"
             f"{proof['verificationApi']} 的历史 runtime 可执行字节匹配记录；链 {proof['chainId']}，"
             f"部署区块 {proof['deployment']['blockNumber']}；{target}:{proof['contract']}，solc {proof['compiler']}。"
             "同名的原登记地址另保留独立范围。")
    return write_job(case, label, {target: data}, {}, [], proof["compiler"], target, proof["contract"], basis, "")


def export_phoenix(case, label):
    base = ROOT / "misc/dataset-workbench/source-supplement-runs/20261125-phoenix-router/files"
    verification = base / "verification.json"
    runtime = base / "library-runtime.json"
    trace = base / "getter-trace.json"
    verified, historical, lookup = (load(path) for path in (verification, runtime, trace))
    if (verified["runtimeMatch"] != "match" or verified["address"].lower() != historical["address"].lower()
            or verified["runtimeBytecode"]["onchainBytecode"].lower() != historical["runtime"].lower()
            or historical["block_hash"] != lookup["block_hash"]
            or lookup["call"]["output"][-40:].lower() != historical["address"][2:].lower()):
        raise ValueError("Historical router address or runtime differs from verification")
    compilation = verified["compilation"]
    target, contract = compilation["fullyQualifiedName"].rsplit(":", 1)
    sources = {normalize(name): row["content"].encode() for name, row in verified["sources"].items()}
    if sources[target] != (base / target).read_bytes():
        raise ValueError("Historical source bytes differ from the verified router")
    basis = (f"Sourcify #{verified['matchId']}，链 {verified['chainId']}；{target}:{contract}；历史区块 "
             f"{historical['block_number']} 的配置读取与 runtime 归档独立核对该路由部署。源档 "
             f"{verification.relative_to(ROOT).as_posix()}（SHA-256 {digest(verification.read_bytes())}）。")
    return write_job(case, label, sources, compilation["compilerSettings"], [], compilation["compilerVersion"],
                     target, contract, basis, "")


def main():
    formal, pending = member_ids()
    jobs, gaps, rejected = {}, {}, {}
    index = HERE / "index.json"
    prior = load(index) if index.exists() else {"jobs": [], "gaps": {}}
    previous = {job["id"]: job for job in prior["jobs"]}
    specs = [(export, spec) for spec in [*event_specs(pending), *formal_specs(formal)]]
    specs += [(export_explorer, spec) for spec in explorer_specs(formal)]
    specs += [(export_seller, ("test_cases/dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report", "token-seller")),
              (export_netm, ("test_cases/netm-cve-2018-19832", "netm-e30")),
              (export_phoenix, ("test_cases/dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report", "uniswap-router"))]
    specs.sort(key=lambda row: ("0x2ef27bf4" not in row[1][0], row[1][0], row[1][1]))
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(method, *spec): spec for method, spec in specs}
        for future in as_completed(futures):
            spec = futures[future]
            case, label = spec[:2]
            try:
                job = future.result()
            except (KeyError, ValueError, OSError, subprocess.SubprocessError) as exc:
                rejected[f"{case}/{label}"] = str(exc)
                continue
            jobs[job["id"]] = job
            if job.get("gap"):
                gaps.setdefault(case, set()).add(job["gap"])
            write_json(index, {"jobs": sorted((previous | jobs).values(), key=lambda row: row["id"]),
                               "gaps": prior["gaps"] | {case: "；".join(sorted(items)) for case, items in gaps.items()}})
    covered = {case for job in jobs.values() for case in job["cases"]}
    for layer, ids in (("test_cases", formal), ("pending_review", pending)):
        for cid in sorted(ids):
            case = f"{layer}/{cid}"
            failures = [f"{label.rsplit('/', 1)[1]}：{reason}" for label, reason in rejected.items() if label.startswith(case+"/")]
            if failures:
                gaps.setdefault(case, set()).update(failures)
            elif case not in covered:
                gaps[case] = {FORMAL_GAPS.get(cid, DEFAULT_GAP)}
    write_json(index, {"jobs": sorted(jobs.values(), key=lambda row: row["id"]),
                       "gaps": {case: "；".join(sorted(items)) for case, items in gaps.items()}})
    print(f"{len(jobs)} jobs, {len(covered)} cases, {len(gaps)} case gaps, {len(rejected)} rejected archives")
    for key, reason in rejected.items():
        print(f"{key} {reason}")


if __name__ == "__main__":
    main()
