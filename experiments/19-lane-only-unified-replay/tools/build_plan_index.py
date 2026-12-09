#!/usr/bin/env python3
"""Build the frozen 117-case lane-only replay index from versioned inputs."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP19 = REPO_ROOT / "experiments/19-lane-only-unified-replay"
EXP16 = REPO_ROOT / "experiments/16-gt-evidence-sufficiency-audit"
EXP17 = REPO_ROOT / "experiments/17-generic-expansion-validation"
EXP18 = REPO_ROOT / "experiments/18-evidence-lane-expansion"
DATASET_MANIFEST = REPO_ROOT / "datasets/manifest.json"
INDEX16 = EXP16 / "optimized/plan-index-v2.json"
ORACLE16 = EXP16 / "oracle/gt-witnesses-v1.json"
INDEX17 = EXP17 / "plans/plan-index-v1.json"
RETEST17 = EXP17 / "plans/infrastructure-retest-plan-index-v1.json"
ORACLE17 = EXP17 / "oracle/registered-source-anchors-v1.json"
ADJUDICATION17 = EXP17 / "evaluation/gap-adjudication-v1.json"
LANE_CONFIG = EXP18 / "config/evidence-lanes-v1.json"
EXTRACTOR = EXP17 / "tools/extract_infrastructure_retest.py"

EXPECTED_HASHES = {
    DATASET_MANIFEST: "05eaa9e570c2808dcfffa402e8d2dafb760c5b1e4529d5480d571c01683564f9",
    INDEX16: "310e5ee4b4757424d62f49ecbfea39369f069e4bc7edff86b6e77ae9432cf423",
    ORACLE16: "87f19acbc5fcc00c1c45a7e825dbd2f156c3d0e834892508bb51deb96f5aec10",
    INDEX17: "0d6bb110c7ee85b31f3778aa4c22bfe782275f29b2907fe3d1eb6f1673fc4c2c",
    RETEST17: "1d2a62c620f771926c959f2b74b7cab4ae220eba7070be458a447a7a009500db",
    ORACLE17: "bd248bf51c1f10181ca9b4a4b1c8ef28dc642d7335c0ae5d17c394d8bd4b29e7",
    ADJUDICATION17: "7cf2a9df6d251b6cc7a8e1e8861a6f46e303b8c141951fbd59073833c7f5b3b4",
    LANE_CONFIG: "fcc782c342727bbc47e477594ae71c1cb2e20ef80369cc70ef99ebb0937a8a5d",
    EXTRACTOR: "c087d587a3d8af8ec7628df74f660d46d20043344ccb41d1f0b1e97239ec6d2e",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def relative(path: Path) -> str:
    return str(path.relative_to(REPO_ROOT))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=EXP19 / "config/plan-index-v1.json",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    for path, expected in EXPECTED_HASHES.items():
        actual = sha256_file(path)
        if actual != expected:
            raise ValueError(f"frozen input changed: {relative(path)}: {actual}")

    index16 = load_json(INDEX16)
    oracle16 = load_json(ORACLE16)
    findings16 = {item["sample_id"]: item["finding_id"] for item in oracle16["samples"]}
    samples: list[dict[str, Any]] = []
    for item in index16["samples"]:
        plan_path = EXP16 / item["plan"]
        if sha256_file(plan_path) != item["plan_sha256"]:
            raise ValueError(f"experiment-16 plan changed: {item['sample_id']}")
        samples.append(
            {
                "sample_id": item["sample_id"],
                "case_id": item["case_id"],
                "finding_id": findings16[item["sample_id"]],
                "source_cohort": "experiment_16",
                "plan": relative(plan_path),
                "plan_sha256": item["plan_sha256"],
                "plan_replacement": False,
            }
        )

    retest = load_json(RETEST17)
    replacements = {item["sample_id"]: item for item in retest["samples"]}
    oracle17 = load_json(ORACLE17)
    findings17 = {item["sample_id"]: item["finding_id"] for item in oracle17["samples"]}
    for item in load_json(INDEX17)["samples"]:
        replacement = replacements.get(item["sample_id"])
        if replacement:
            plan_path = REPO_ROOT / replacement["active_plan"]
            plan_sha256 = replacement["active_plan_sha256"]
        else:
            plan_path = EXP17 / item["plan"]
            plan_sha256 = item["plan_sha256"]
        if sha256_file(plan_path) != plan_sha256:
            raise ValueError(f"experiment-17 active plan changed: {item['sample_id']}")
        samples.append(
            {
                "sample_id": item["sample_id"],
                "case_id": item["case_id"],
                "finding_id": findings17[item["sample_id"]],
                "source_cohort": "experiment_17",
                "plan": relative(plan_path),
                "plan_sha256": plan_sha256,
                "plan_replacement": bool(replacement),
            }
        )

    sample_ids = [item["sample_id"] for item in samples]
    case_ids = [item["case_id"] for item in samples]
    if len(samples) != 117 or len(set(sample_ids)) != 117 or len(set(case_ids)) != 117:
        raise ValueError("expected 117 unique samples and case IDs")

    required16 = sum(
        bool(anchor.get("required", True))
        for sample in oracle16["samples"]
        for anchor in sample["anchors"]
    )
    adjudication = load_json(ADJUDICATION17)
    invalid17 = {
        (item["case_id"], item["anchor_id"])
        for item in adjudication["decisions"]
        if item["decision"] != "required_witness_gap"
    }
    required17 = sum(
        (sample["case_id"], anchor["id"]) not in invalid17
        for sample in oracle17["samples"]
        for anchor in sample["anchors"]
    )
    if (required16, required17) != (99, 320):
        raise ValueError(f"unexpected anchor totals: {(required16, required17)}")

    output = {
        "schema_version": 1,
        "scope": "frozen lane-only unified replay; known focus; no post-result tuning",
        "dataset_manifest": relative(DATASET_MANIFEST),
        "dataset_manifest_sha256": sha256_file(DATASET_MANIFEST),
        "extractor": relative(EXTRACTOR),
        "extractor_sha256": sha256_file(EXTRACTOR),
        "lane_config": relative(LANE_CONFIG),
        "lane_config_sha256": sha256_file(LANE_CONFIG),
        "sample_count": len(samples),
        "effective_anchor_count": required16 + required17,
        "cohorts": {
            "experiment_16": {"cases": 26, "effective_anchors": required16},
            "experiment_17": {"cases": 91, "effective_anchors": required17},
        },
        "active_plan_replacements": sorted(replacements),
        "samples": samples,
    }
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    write_json(output_path, output)
    print(
        json.dumps(
            {
                "output": relative(output_path),
                "samples": len(samples),
                "effective_anchors": required16 + required17,
                "sha256": sha256_file(output_path),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

