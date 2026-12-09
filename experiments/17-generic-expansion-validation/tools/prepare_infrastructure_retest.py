#!/usr/bin/env python3
"""Prepare versioned plans and a current-source oracle for the four failed cases."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"
DATASET_MANIFEST = REPO_ROOT / "datasets/manifest.json"
PARENT_PLAN_INDEX = EXP_DIR / "plans/plan-index-v1.json"
CONTEXT_PLAN_INDEX = EXP_DIR / "plans/context-repair-plan-index-v1.json"
PLAN_INDEX = EXP_DIR / "plans/infrastructure-retest-plan-index-v1.json"
ORACLE = EXP_DIR / "oracle/infrastructure-retest-anchors-v1.json"
COMPILER_PROVENANCE = EXP_DIR / "environment/solc-0.8.1-exact-v1.json"
EXTRACTOR = EXP_DIR / "tools/extract_infrastructure_retest.py"

SAMPLES = (
    (
        "sample-033",
        "dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report",
        "V-1",
        "plans/sample-033-plan-v1.json",
    ),
    ("sample-071", "pooltogether-draw-h2", "H-02", "plans/sample-071-plan-v2.json"),
    ("sample-088", "wallet-v1", "V-1", "plans/sample-088-plan-v2.json"),
    ("sample-091", "yield-m7", "M-07", "plans/sample-091-plan-v2.json"),
)

OFFICIAL_SOLC = {
    "version": "0.8.1",
    "long_version": "0.8.1+commit.df193b15",
    "release": "soljson-v0.8.1+commit.df193b15.js",
    "source_url": "https://binaries.soliditylang.org/bin/soljson-v0.8.1+commit.df193b15.js",
    "list_url": "https://binaries.soliditylang.org/bin/list.json",
    "published_sha256": "f77f141e5fed9594b28342e2c630ac6d48f2a724e4383a457881acd7fa62b1cf",
    "module_path": "experiments/17-generic-expansion-validation/environment/solcjs-exact/0.8.1",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def registered_sources_sha256(paths: list[str]) -> str:
    digest = hashlib.sha256()
    for value in sorted(set(paths)):
        relative = value.encode("utf-8")
        payload = (REPO_ROOT / value).read_bytes()
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(len(payload).to_bytes(8, "big"))
        digest.update(payload)
    return digest.hexdigest()


def source_record(case: dict[str, Any], path: str) -> dict[str, Any]:
    matches = [item for item in case["source_files"] if item["path"] == path]
    if len(matches) != 1:
        raise ValueError(f"source record is not unique: {case['case_id']}:{path}")
    return matches[0]


def prepare_wallet(case: dict[str, Any]) -> None:
    old_path = EXP_DIR / "plans/sample-088-plan-v1.json"
    old = load_json(old_path)
    plan = copy.deepcopy(old)
    path = "datasets/test_cases/wallet-v1/buggy/MainContractFlattened.sol"
    record = source_record(case, path)
    if record.get("target_scope") is not None:
        raise ValueError("wallet source unexpectedly has a target scope")
    unit = plan["compilation_units"][0]
    unit.update(
        {
            "source_dir": "datasets/test_cases/wallet-v1/buggy",
            "entrypoint": "MainContractFlattened.sol",
            "entrypoint_sha256": record["sha256"],
            "source_tree_sha256": registered_sources_sha256([path]),
            "source_tree_basis": "registered_sources",
            "compiler_version": "0.4.17",
            "solcjs_module_env": "EXP17_SOLCJS_0_4_17",
            "remappings": [],
            "target_source_paths": [path],
            "source_aliases": {"MainContractFlattened.sol": path},
            "target_scope_source_path": None,
            "target_scope": None,
        }
    )
    write_json(EXP_DIR / "plans/sample-088-plan-v2.json", plan)


def prepare_yield(case: dict[str, Any]) -> None:
    old = load_json(EXP_DIR / "plans/sample-091-plan-v1.json")
    plan = copy.deepcopy(old)
    path = "datasets/test_cases/yield-m7/buggy/JoinFactory.sol"
    record = source_record(case, path)
    scope = record.get("target_scope")
    if not scope:
        raise ValueError("yield source target scope is missing")
    unit = plan["compilation_units"][0]
    if unit["entrypoint_sha256"] != record["sha256"]:
        raise ValueError("yield plan no longer matches the registered source")
    if unit["source_tree_sha256"] != registered_sources_sha256([path]):
        raise ValueError("yield registered-source tree binding differs")
    unit["target_scope_source_path"] = path
    unit["target_scope"] = copy.deepcopy(scope)
    write_json(EXP_DIR / "plans/sample-091-plan-v2.json", plan)


def evidence_oracle(
    case: dict[str, Any], sample_id: str, finding_id: str, plan_path: Path
) -> dict[str, Any]:
    reference_path = REPO_ROOT / case["directory"] / "description/assets/evaluation-reference.json"
    reference = load_json(reference_path)
    matches = [item for item in reference["findings"] if item["id"] == finding_id]
    if len(matches) != 1:
        raise ValueError(f"finding is not unique: {case['case_id']}:{finding_id}")
    finding = matches[0]
    anchors: list[dict[str, Any]] = []
    for evidence in finding["evidence"]:
        if evidence["kind"] != "source":
            continue
        source_path = f"{case['directory']}/{evidence['path']}"
        source = REPO_ROOT / source_path
        if sha256_file(source) != evidence["sha256"]:
            raise ValueError(f"source hash differs: {source_path}")
        lines = source.read_text(encoding="utf-8").splitlines()
        quote = "\n".join(lines[evidence["start_line"] - 1 : evidence["end_line"]])
        if quote != evidence["quote"]:
            raise ValueError(f"source quote differs: {case['case_id']}:{evidence['id']}")
        anchors.append(
            {
                "id": evidence["id"],
                "kind": "registered_source_span",
                "source_path": source_path,
                "source_sha256": evidence["sha256"],
                "line_start": evidence["start_line"],
                "line_end": evidence["end_line"],
                "supports": evidence["supports"],
                "quote_sha256": hashlib.sha256(evidence["quote"].encode("utf-8")).hexdigest(),
            }
        )
    plan = load_json(plan_path)
    return {
        "sample_id": sample_id,
        "case_id": case["case_id"],
        "finding_id": finding_id,
        "review_status": "source_checked",
        "reference_path": str(reference_path.relative_to(REPO_ROOT)),
        "reference_sha256": sha256_file(reference_path),
        "navigation": plan["focus"],
        "anchors": anchors,
    }


def main() -> int:
    manifest = load_json(DATASET_MANIFEST)
    cases = {item["case_id"]: item for item in manifest["cases"]}
    prepare_wallet(cases["wallet-v1"])
    prepare_yield(cases["yield-m7"])

    module_path = REPO_ROOT / OFFICIAL_SOLC["module_path"]
    soljson = module_path / "soljson.js"
    loader = module_path / "index.js"
    if sha256_file(soljson) != OFFICIAL_SOLC["published_sha256"]:
        raise ValueError("official solc 0.8.1 checksum differs")
    compiler = {
        "schema_version": 1,
        "authority": "Solidity official binaries repository",
        **OFFICIAL_SOLC,
        "local_soljson_sha256": sha256_file(soljson),
        "loader_path": str(loader.relative_to(REPO_ROOT)),
        "loader_sha256": sha256_file(loader),
        "wrapper_path": "experiments/17-generic-expansion-validation/environment/solcjs/node_modules/solc-0-8-1/wrapper.js",
        "wrapper_sha256": sha256_file(
            EXP_DIR / "environment/solcjs/node_modules/solc-0-8-1/wrapper.js"
        ),
        "npm_tag_correction": (
            "the npm package tagged solc@0.8.1 embeds compiler 0.8.0; the official "
            "hash-bound release is used without modifying the npm package"
        ),
    }
    write_json(COMPILER_PROVENANCE, compiler)

    plan_samples: list[dict[str, Any]] = []
    oracle_samples: list[dict[str, Any]] = []
    for sample_id, case_id, finding_id, relative_plan in SAMPLES:
        plan_path = EXP_DIR / relative_plan
        plan_samples.append(
            {
                "sample_id": sample_id,
                "case_id": case_id,
                "finding_id": finding_id,
                "active_plan": str(plan_path.relative_to(REPO_ROOT)),
                "active_plan_sha256": sha256_file(plan_path),
                "historical_plan": (
                    f"experiments/17-generic-expansion-validation/plans/{sample_id}-plan-v1.json"
                ),
                "historical_plan_sha256": sha256_file(
                    EXP_DIR / f"plans/{sample_id}-plan-v1.json"
                ),
            }
        )
        oracle_samples.append(
            evidence_oracle(cases[case_id], sample_id, finding_id, plan_path)
        )

    plan_index = {
        "schema_version": 1,
        "scope": "versioned infrastructure retest of the four experiment-17 extraction failures",
        "historical_results_overwritten": False,
        "parent_plan_index": str(PARENT_PLAN_INDEX.relative_to(REPO_ROOT)),
        "parent_plan_index_sha256": sha256_file(PARENT_PLAN_INDEX),
        "context_repair_plan_index": str(CONTEXT_PLAN_INDEX.relative_to(REPO_ROOT)),
        "context_repair_plan_index_sha256": sha256_file(CONTEXT_PLAN_INDEX),
        "current_dataset_manifest": str(DATASET_MANIFEST.relative_to(REPO_ROOT)),
        "current_dataset_manifest_sha256": sha256_file(DATASET_MANIFEST),
        "compiler_provenance": str(COMPILER_PROVENANCE.relative_to(REPO_ROOT)),
        "compiler_provenance_sha256": sha256_file(COMPILER_PROVENANCE),
        "extractor": str(EXTRACTOR.relative_to(REPO_ROOT)),
        "extractor_sha256": sha256_file(EXTRACTOR),
        "sample_count": len(plan_samples),
        "samples": plan_samples,
    }
    write_json(PLAN_INDEX, plan_index)
    write_json(
        ORACLE,
        {
            "schema_version": 1,
            "scope": "current registered-source spans for the four infrastructure retest cases",
            "current_dataset_manifest": str(DATASET_MANIFEST.relative_to(REPO_ROOT)),
            "current_dataset_manifest_sha256": sha256_file(DATASET_MANIFEST),
            "input_to_extractor": False,
            "sample_count": len(oracle_samples),
            "anchor_count": sum(len(item["anchors"]) for item in oracle_samples),
            "samples": oracle_samples,
        },
    )
    print(
        json.dumps(
            {
                "plans": len(plan_samples),
                "anchors": sum(len(item["anchors"]) for item in oracle_samples),
                "status": "prepared",
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
