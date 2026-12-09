"""Select case-scoped pending-review source packages from experiment 282."""

import argparse
from collections import Counter, defaultdict
from functools import cache
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
STORE = ROOT / "datasets/scanner_inputs/r405"
INTAKE = ROOT / "experiments/282-scanner-source-intake"
INPUT_HASHES = {
    ROOT / "datasets/pending_review/manifest.json": "814d47446a7c050428d7973b3b4ef1427c1bec167407218da7308f684108f312",
    STORE / "index.json": "b2bc15b9af3f6eb01b5ba373a0615a11d93384e4e2774296b43f2b18571e8e78",
    INTAKE / "c4-result.json": "683ede50697e7acb87f7440da5115c040e847b0515008a95190a2ec37c260e18",
    INTAKE / "events-result.json": "95ee6683109c25e8dd744e66603b608cf5b5e419bd41237697be9ab8a13cd316",
}
DEPENDENCY_GAPS = {
    "2025-05-blackhole": "固定提交与已查父提交缺少可用包锁，未找到匹配部署的依赖版本。",
    "2024-07-karak": "仓库留存的构建元数据与本案 Vault 源码哈希不匹配，并引用了审计树中缺失的文件。",
    "2025-01-iq-ai": "历史 Fraxtal 构建的主文件与登记的审计源码哈希不匹配。",
}
SCOPE_GAPS = {
    "panoptic-2025-12-h01": (
        "原生产白名单仅含 RiskEngine，登记根因所在的同文件独立声明 BuilderWallet 及构建端 "
        "BuilderFactory 均未列为目标。"
    ),
    "secured-finance-2026-09-orderbook": (
        "生产目标仅覆盖发行版 1.5.0 的 TokenVault。LendingMarket 和 LendingMarketController "
        "各有独立的纯上下文编译包，逐市场缺事发时的代理、注册索引和实现映射。"
    ),
}


def _read_frozen(path):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != INPUT_HASHES[path]:
        raise ValueError(f"Changed r405 pending input: {path.relative_to(ROOT)}")
    return json.loads(raw)


def _package_key(case_id, path):
    key = (ROOT / path).relative_to(STORE).as_posix()
    parts = PurePosixPath(key).parts
    if len(parts) != 3 or parts[:2] != ("pending_review", case_id) or not key.endswith(".json"):
        raise ValueError(f"Package is outside its pending case: {key}")
    return key


def _check_descriptor(key, case_id, receipt):
    raw = (STORE / key).read_bytes()
    if sha256(raw).hexdigest() != receipt["descriptor_sha256"]:
        raise ValueError(f"Changed package descriptor: {key}")
    doc = json.loads(raw)
    if (doc["layer"], doc["case_id"], doc["bundle_id"], doc["registry_version"]) != (
        "pending_review", case_id, PurePosixPath(key).stem, 405
    ):
        raise ValueError(f"Unexpected package identity: {key}")
    prefix = ("datasets", "pending_review", case_id, "buggy")
    for path in doc["registered_sources"].values():
        parts = PurePosixPath(path).parts
        if parts[:4] != prefix or ".." in parts:
            raise ValueError(f"Registered source is outside its case: {key}, {path}")
    config = doc["config"]
    production = set(config["production"])
    dependencies = set(config["dependencies"])
    if (production & dependencies or production | dependencies != doc["sources"].keys()
            or production != config["contracts"].keys()
            or not production <= doc["registered_sources"].keys()):
        raise ValueError(f"Unexpected production scope: {key}")
    if receipt["status"] in {"ready", "context_only"} and receipt["production"] != config["contracts"]:
        raise ValueError(f"Production scope differs from the compile receipt: {key}")
    if receipt["status"] == "ready" and not production:
        raise ValueError(f"Ready package without production targets: {key}")
    if receipt["status"] == "context_only" and production:
        raise ValueError(f"Context package with production targets: {key}")
    return doc


@cache
def _inventory():
    registry = _read_frozen(ROOT / "datasets/pending_review/manifest.json")
    registry_cases = {row["case_id"]: row for row in registry["cases"]}
    code4rena = _read_frozen(INTAKE / "c4-result.json")
    incidents = _read_frozen(INTAKE / "events-result.json")["cases"]
    index = _read_frozen(STORE / "index.json")
    if (index["registry_version"] != 405 or registry["registry_version_at_transfer"] != 405
            or len(registry_cases) != len(registry["cases"])
            or any(row["directory"] != f"datasets/pending_review/{case_id}"
                   for case_id, row in registry_cases.items())):
        raise ValueError("Unexpected pending registry identity")
    if code4rena.keys() & incidents.keys() or code4rena.keys() | incidents.keys() != registry_cases.keys():
        raise ValueError("Intake case coverage differs from the pending registry")

    paths = {
        case_id: [group[field] for group in groups for field in ("bundle", "closed_subset") if group[field]]
        for case_id, groups in code4rena.items()
    }
    paths.update({
        case_id: [bundle["descriptor"] for bundle in event["bundles"]]
        for case_id, event in incidents.items()
    })
    used = set()
    inventory = {}
    for case_id, package_paths in sorted(paths.items()):
        packages = []
        for path in sorted(package_paths):
            key = _package_key(case_id, path)
            if key in used:
                raise ValueError(f"Repeated package: {key}")
            used.add(key)
            receipt = index["packages"][key]
            doc = _check_descriptor(key, case_id, receipt)
            packages.append((key, receipt, doc))
        inventory[case_id] = packages
    indexed = {key for key in index["packages"] if key.startswith("pending_review/")}
    if used != indexed:
        raise ValueError("Intake package coverage differs from the pending index")
    return inventory


def pending_jobs():
    """Map each scannable case to its own accepted production packages."""
    jobs = {}
    for case_id, packages in _inventory().items():
        ready = [{"package": key} for key, receipt, _ in packages if receipt["status"] == "ready"]
        if ready:
            jobs[case_id] = ready
    return jobs


def pending_gaps():
    """Describe source, compile, and evaluation-scope gaps."""
    gaps = dict(SCOPE_GAPS)
    for case_id, packages in _inventory().items():
        for _, receipt, doc in packages:
            status = receipt["status"]
            if status == "incomplete_imports":
                ready = {
                    unit for _, row, accepted in packages if row["status"] == "ready"
                    for unit in accepted["config"]["production"]
                }
                provenance = doc["provenance"]
                missing = sorted(provenance["registered_targets"].keys() - ready)
                repo = provenance["audit_commit"].split("@")[0].split("/")[-1]
                scope = "仅局部可运行" if ready else "整案待补"
                gaps[case_id] = (
                    f"{scope}。{DEPENDENCY_GAPS[repo]}未纳入可扫描包的登记文件为 {', '.join(missing)}。"
                )
            elif status == "blocked":
                gaps[case_id] = "审计树导入已闭合。尚缺固定编译器 0.8.31-pre.1（Osaka）的可用文件，编译验收阻塞。"
    return gaps


def verify_sources():
    """Check source identity and read ready packages through Scanner's project reader."""
    import sys
    sys.path.insert(0, str(INTAKE))
    from inputs import checked_sources, make_job
    from pack import frozen_rows

    code4rena = _read_frozen(INTAKE / "c4-result.json")
    incidents = _read_frozen(INTAKE / "events-result.json")["cases"]
    records = frozen_rows()
    pins = defaultdict(set)
    equivalent = defaultdict(list)
    source_hashes = set()
    source_count = 0
    ready_unit_count = 0
    evaluation_markers = (
        "datasets/pending_review/", "datasets/test_cases/", "description/assets/evaluation-reference.json",
        "pending_human_review", "proposed_categories",
    )
    for case_id, packages in _inventory().items():
        registered = records["pending_review", case_id]
        source_count += len(registered)
        if case_id in code4rena:
            audit_pin, = {group["pin"] for group in code4rena[case_id]}
            pins[audit_pin].add(case_id)
            expected = set()
            for _, _, doc in packages:
                origin = doc["provenance"]
                if origin["audit_commit"] != audit_pin:
                    raise ValueError(f"Audit commit differs within {case_id}")
                expected.update(origin["registered_targets"].values())
        else:
            expected = {
                row["path"] for row in incidents[case_id]["registered_sources"].values()
                if registered.get(row["path"], {}).get("sha256") == row["sha256"]
            }
        if expected != registered.keys():
            raise ValueError(f"Acquisition does not cover the frozen source records for {case_id}")
        for path, record in registered.items():
            if sha256((ROOT / path).read_bytes()).hexdigest() != record["sha256"]:
                raise ValueError(f"Registered source changed: {path}")
        for key, receipt, doc in packages:
            if receipt["status"] != "ready":
                checked_sources(doc)
                continue
            job = make_job(STORE / key, doc)
            for source in job["sources"]:
                path = source["path"]
                if (source["unit"] != path or case_id in path
                        or {"pending_review", "test_cases", "description", "buggy"} & set(PurePosixPath(path).parts)
                        or source["contracts"] != receipt["production"].get(path)):
                    raise ValueError(f"Unexpected Scanner source path or scope: {key}, {path}")
                if any(marker in source["text"] for marker in (case_id, *evaluation_markers)):
                    raise ValueError(f"Case or evaluation artifact marker in source: {key}, {path}")
                source_hashes.add(source["sha256"])
            ready_unit_count += len(job["sources"])
            content = json.dumps([receipt["version"], doc["config"], doc["sources"]], sort_keys=True)
            equivalent[sha256(content.encode()).hexdigest()].append(key)
    return {
        "registered_sources": source_count,
        "ready_solidity_unit_references": ready_unit_count,
        "distinct_ready_source_contents": len(source_hashes),
        "audit_repo_commit_pins": len(pins),
        "audit_pins_with_multiple_cases": sum(len(cases) > 1 for cases in pins.values()),
        "audit_cases_in_shared_pins": sum(len(cases) for cases in pins.values() if len(cases) > 1),
        "distinct_ready_source_config_compiler_identities": len(equivalent),
        "equal_ready_package_groups": [paths for paths in equivalent.values() if len(paths) > 1],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-sources", action="store_true", help="Recheck frozen source bytes and scopes locally")
    args = parser.parse_args()
    inventory = _inventory()
    jobs = pending_jobs()
    gaps = pending_gaps()
    result = {
        "cases": len(inventory),
        "scannable_cases": len(jobs),
        "package_statuses": Counter(receipt["status"] for rows in inventory.values() for _, receipt, _ in rows),
        "partial_dependency_cases": len((gaps.keys() - SCOPE_GAPS.keys()) & jobs.keys()),
        "scope_gap_cases": len(SCOPE_GAPS),
        "blocked_cases": len(gaps.keys() - jobs.keys()),
        "gaps": gaps,
    }
    if args.verify_sources:
        result.update(verify_sources())
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
