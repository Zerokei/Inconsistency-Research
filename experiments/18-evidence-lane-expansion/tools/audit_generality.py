#!/usr/bin/env python3
"""Audit that the lane selector is uniform and free of case-specific literals."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP = REPO_ROOT / "experiments/18-evidence-lane-expansion"
EXP17 = REPO_ROOT / "experiments/17-generic-expansion-validation"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    v1_path = EXP / "tools/extract_evidence_lanes_v1.py"
    v3_path = EXP / "tools/extract_evidence_lanes_v3.py"
    config_path = EXP / "config/evidence-lanes-v1.json"
    dev_path = EXP / "config/development-cases-v1.json"
    oracle_path = EXP17 / "oracle/registered-source-anchors-v1.json"
    dev_run_path = EXP / "results/development-v3/run-index.json"
    full_run_path = EXP / "results/full-replay-v3/run-index.json"
    v1_source = v1_path.read_text(encoding="utf-8")
    v3_source = v3_path.read_text(encoding="utf-8")
    source = v1_source + "\n" + v3_source
    development = load_json(dev_path)
    oracle = load_json(oracle_path)
    dev_run = load_json(dev_run_path)
    full_run = load_json(full_run_path)

    forbidden_literals: set[str] = set()
    forbidden_literals.update(item["case_id"] for item in development["samples"])
    for sample in oracle["samples"]:
        forbidden_literals.add(sample["case_id"])
        forbidden_literals.update(item["source_path"] for item in sample["anchors"])
    literal_hits = sorted(item for item in forbidden_literals if item and item in source)

    limit_profiles: set[str] = set()
    lane_capsules = 0
    for run in full_run["samples"]:
        if run["status"] != "success":
            continue
        facts = load_json(REPO_ROOT / run["facts"]["path"])
        for capsule in facts["capsules"]:
            if not capsule["limits"].get("v3_lane_functions"):
                continue
            lane_capsules += 1
            profile = {
                key: value
                for key, value in capsule["limits"].items()
                if key.startswith("v3_")
            }
            limit_profiles.add(json.dumps(profile, sort_keys=True))

    dev_by_sample = {item["sample_id"]: item for item in dev_run["samples"]}
    full_by_sample = {item["sample_id"]: item for item in full_run["samples"]}
    stability: list[dict[str, Any]] = []
    for selected in development["samples"]:
        sample_id = selected["sample_id"]
        dev_record = dev_by_sample[sample_id]
        full_record = full_by_sample[sample_id]
        dev_capsules = [(item["kind"], item["sha256"]) for item in dev_record["capsules"]]
        full_capsules = [(item["kind"], item["sha256"]) for item in full_record["capsules"]]
        stability.append(
            {
                "sample_id": sample_id,
                "facts_identical": dev_record["facts"]["sha256"] == full_record["facts"]["sha256"],
                "capsules_identical": dev_capsules == full_capsules,
            }
        )

    checks = [
        {
            "id": "no_case_or_source_literals",
            "passed": not literal_hits,
            "detail": {"hits": literal_hits},
        },
        {
            "id": "extractor_does_not_load_evaluation_files",
            "passed": all(
                token not in source
                for token in (
                    "development-cases-v1.json",
                    "registered-source-anchors-v1.json",
                    "gap-adjudication-v1.json",
                    "ac_categories.json",
                )
            ),
            "detail": {},
        },
        {
            "id": "uniform_lane_limit_profile",
            "passed": len(limit_profiles) == 1,
            "detail": {"profiles": len(limit_profiles), "lane_capsules": lane_capsules},
        },
        {
            "id": "run_binds_frozen_config",
            "passed": full_run["config_sha256"] == sha256_file(config_path),
            "detail": {"config_sha256": sha256_file(config_path)},
        },
        {
            "id": "complete_registry_remainder_replay",
            "passed": full_run["sample_count"] == 91,
            "detail": {"sample_count": full_run["sample_count"]},
        },
        {
            "id": "development_full_byte_stability",
            "passed": all(item["facts_identical"] and item["capsules_identical"] for item in stability),
            "detail": {"samples": stability},
        },
    ]
    output = {
        "schema_version": 1,
        "status": "passed" if all(item["passed"] for item in checks) else "failed",
        "scope": "code/configuration generality; not a proof of unseen-project recall",
        "extractor_v1": {"path": str(v1_path.relative_to(REPO_ROOT)), "sha256": sha256_file(v1_path)},
        "extractor_v3": {"path": str(v3_path.relative_to(REPO_ROOT)), "sha256": sha256_file(v3_path)},
        "config": {"path": str(config_path.relative_to(REPO_ROOT)), "sha256": sha256_file(config_path)},
        "checks": checks,
        "limitations": [
            "V1 is the code-frozen complete replay; V3 was created after inspecting V1's sole regression case.",
            "The selector uses target_scope and registered source identity, but no case-specific value.",
            "The 91 cases were already known to the broader research project.",
        ],
    }
    output_path = EXP / "evaluation/generality-audit-v1.json"
    write_json(output_path, output)
    print(json.dumps({"status": output["status"], "checks": len(checks)}, sort_keys=True))
    return 0 if output["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
