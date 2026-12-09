"""Freeze the registry-235 production-source census inputs without reading GT."""

import argparse
import base64
import gzip
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
from source_target_scope import require_scope_coverage

REGISTRY = "experiments/114-counterparty-pairing-gt-scope/registry-235.json.gz"
REGISTRY_GZIP_SHA = "71441837019195923cde652edccf6bcd3e7b95e5e43a22c0809f69076460c0e9"
REGISTRY_SHA = "3396933642ccc197b9f045abe6a79dc7df6691df6d8fecdecc638074e7553429"
HISTORICAL = "experiments/99-initialization-audit/scope.json"
HISTORICAL_SHA = "482264765e8bb3e1cc94a24a7d00bce583c1ebcc1c262a5526267fcb5f852630"
DEVELOPMENT = "experiments/116-cross-contract-source-authorization/inventory.json"
DEVELOPMENT_SHA = "ecedad7a0a92b9639ec38218f79763287b3199518afdc5396365825f08b33b08"
NON_PRODUCTION_PROVENANCE = {"public-reproduction", "reconstructed"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def bound(path, expected):
    file = (ROOT / path).resolve(strict=True)
    require(file.is_relative_to(ROOT), f"Source outside repository: {path}")
    raw = file.read_bytes()
    require(digest(raw) == expected, f"SHA-256 mismatch: {path}")
    return raw


def spec(row):
    return {"path": row["path"], "sha256": row["sha256"], "target_scope": row.get("target_scope")}


def audit_project_id(audit):
    return re.sub(r"[^a-z0-9-]+", "-", audit.split("/", 1)[1].lower()).strip("-")


def contract_body(raw, contract):
    # The sole non-byte-identical equivalence is inherited from experiment 116.
    declarations = list(re.finditer(rb"^(?:abstract )?contract (\w+)\b", raw, re.M))
    require(declarations and declarations[-1][1].decode() == contract, f"Unexpected final declaration: {contract}")
    return raw[declarations[-1].start():].strip()


def development_projects(dev, cases, production, source_bytes):
    archives = {}
    for record in dev["source_archives"]:
        archive = json.loads(bound(record["path"], record["sha256"]))
        parent = Path(record["path"]).parent / "files"
        files = {str(parent / item["path"]): item for item in archive["files"]}
        archives[record["project_id"]] = {
            path: base64.b64decode("".join(files[path]["content"].split()), validate=True) for path in record["files"]
        }

    result = []
    for project in dev["projects"]:
        project_id = project["project_id"]
        case_ids = project["case_ids"]
        registered = {s["path"]: s for case_id in case_ids for s in production[case_id]}
        supplemental = archives.get(project_id, {})
        retained = {}
        for row in project["source_files"]:
            path = row["path"]
            require(path not in retained, f"Duplicate retained source: {path}")
            if path in supplemental:
                raw = bound(path, row["sha256"])
                require(raw == supplemental[path] and row["target_scope"] is None, f"Archive source differs: {path}")
                require_scope_coverage(raw, row["target_scope"])
            else:
                require(row == spec(registered[path]), f"Registry source or target scope differs: {path}")
                raw = source_bytes[path]
            retained[path] = raw

        duplicates = set()
        for row in project["duplicate_sources"]:
            path = row["path"]
            require(path not in duplicates and row["sha256"] == registered[path]["sha256"], f"Duplicate source registration differs: {path}")
            raw, kept = source_bytes[path], retained[row["retained_path"]]
            if row["equivalence"] == "same_bytes":
                require(raw == kept, f"Duplicate bytes differ: {path}")
            else:
                require(project_id == "decent" and row["equivalence"] == "same_contract_body" and row["contract"] == "UTB",
                        f"Unexpected non-byte-identical duplicate: {path}")
                require(contract_body(raw, "UTB") == contract_body(kept, "UTB"), f"UTB implementation bytes differ: {path}")
            duplicates.add(path)
        require(not retained.keys() & duplicates and retained.keys() | duplicates == registered.keys() | supplemental.keys(),
                f"Development workspace membership differs: {project_id}")
        result.append({**project, "development": True,
                       "historical_projects": sorted({cases[case_id]["project"] for case_id in case_ids}),
                       "audits": sorted({cases[case_id]["audit"] for case_id in case_ids})})
    return result


def build_inventory():
    raw = gzip.decompress(bound(REGISTRY, REGISTRY_GZIP_SHA))
    require(digest(raw) == REGISTRY_SHA, "Unpacked registry SHA-256 mismatch")
    registry = json.loads(raw)
    require(registry["registry_version"] == 235, "Expected registry 235")
    expr = {case["case_id"]: case for case in registry["cases"] if case["directory"].startswith("datasets/test_cases/")}
    cases = dict(sorted(expr.items()))
    require(len(cases) == registry["counts"]["test_cases"] == 117, "Registry case population differs")

    historical = json.loads(bound(HISTORICAL, HISTORICAL_SHA))
    groups = defaultdict(list)
    production, source_bytes, rejected = {}, {}, []
    for case_id, case in cases.items():
        directory = f"datasets/test_cases/{case_id}"
        require(case["directory"] == directory, f"Unexpected case directory: {case_id}")
        groups[case["project"]].append(case_id)
        production[case_id] = []
        for row in sorted(case["source_files"], key=lambda source: source["path"]):
            path = row["path"]
            require(path.startswith(directory + "/buggy/") and Path(path).suffix == ".sol" and path not in source_bytes,
                    f"Unexpected registered source path: {path}")
            raw = bound(path, row["sha256"])
            source_bytes[path] = raw
            if row["source_provenance"] in NON_PRODUCTION_PROVENANCE:
                rejected.append({**spec(row), "case_id": case_id, "reason": row["source_provenance"]})
                continue
            raw.decode("utf-8")
            require_scope_coverage(raw, row.get("target_scope"))
            production[case_id].append(row)
    require(set(groups) == set(historical["projects"]), "Registry project names differ from the historical whole-corpus partition")

    dev = json.loads(bound(DEVELOPMENT, DEVELOPMENT_SHA))
    require(dev["registry_version"] == 235 and dev["registry_sha256"] == REGISTRY_SHA, "Development registry differs")
    projects = development_projects(dev, cases, production, source_bytes)
    dev_cases = {case_id for project in projects for case_id in project["case_ids"]}
    for name, case_ids in sorted(groups.items()):
        overlapping = dev_cases.intersection(case_ids)
        if overlapping:
            require(overlapping == set(case_ids), f"Development bundle partially covers historical project: {name}")
            continue
        audits = sorted({cases[case_id]["audit"] for case_id in case_ids})
        require(len(audits) == 1, f"Historical project contains multiple audits: {name}")
        rows = [s for case_id in case_ids for s in production[case_id]]
        retained, duplicates = {}, []
        for row in rows:
            # Different source hashes stay distinct even when the names match.
            key = (row["sha256"], json.dumps(row.get("target_scope"), sort_keys=True))
            if key in retained:
                duplicates.append({"path": row["path"], "sha256": row["sha256"],
                                   "retained_path": retained[key]["path"], "equivalence": "same_bytes"})
            else:
                retained[key] = spec(row)
        projects.append({"project_id": audit_project_id(audits[0]), "case_ids": case_ids, "source_files": list(retained.values()),
                         "duplicate_sources": duplicates, "development": False, "historical_projects": [name], "audits": audits})

    all_cases = Counter(case_id for project in projects for case_id in project["case_ids"])
    require(set(all_cases) == set(cases) and all(count == 1 for count in all_cases.values()), "Case workspace partition differs")
    require(len({row["project_id"] for row in projects}) == len(projects), "Duplicate workspace IDs")
    projects.sort(key=lambda row: row["project_id"])
    return {
        "schema_version": 1,
        "registry_version": 235,
        "registry_snapshot": REGISTRY,
        "registry_snapshot_sha256": REGISTRY_GZIP_SHA,
        "registry_sha256": REGISTRY_SHA,
        "historical_partition": {"path": HISTORICAL, "sha256": HISTORICAL_SHA, "group_key": "registry case.project"},
        "development_inventory": {"path": DEVELOPMENT, "sha256": DEVELOPMENT_SHA},
        "selection": "仅纳入冻结 registry 的 test_cases。按历史项目和审计范围组包，保留不同源码版本；同项目同字节同目标范围的副本折叠。开发集原样复用实验 116，Decent 是跨历史项目的唯一合并。登记的公开复现和重建源码仅作范围记录。",
        "summary": {
            "included_cases": len(cases), "historical_projects": len(groups), "source_workspaces": len(projects),
            "development_workspaces": len(dev["projects"]), "registered_sources": len(source_bytes),
            "omitted_registered_sources": len(rejected), "loaded_sources": sum(len(p["source_files"]) for p in projects),
            "archived_sources": sum(len(row["files"]) for row in dev["source_archives"]),
            "duplicate_sources": sum(len(p["duplicate_sources"]) for p in projects),
        },
        "case_ids_without_registered_sources": [case_id for case_id, case in cases.items() if not case["source_files"]],
        "case_ids_without_production_sources": [case_id for case_id, rows in production.items() if not rows],
        "omitted_registered_sources": rejected,
        "source_archives": dev["source_archives"],
        "projects": projects,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true", help="Rebuild in memory and compare with the frozen bytes")
    mode.add_argument("--out", type=Path, help="Write a new inventory file")
    args = parser.parse_args()
    inventory = build_inventory()
    data = (json.dumps(inventory, ensure_ascii=False, indent=2) + "\n").encode()
    if args.verify:
        require((HERE / "inventory.json").read_bytes() == data, "Frozen inventory differs from recomputed bytes")
    else:
        with args.out.open("xb") as stream:
            stream.write(data)
    print(json.dumps(inventory["summary"]))


if __name__ == "__main__":
    main()
