"""Select a reproducible input-feature-only Judge cost pilot (zero inference)."""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path, PurePosixPath
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_INDEX = (ROOT / "experiments/11-actaint-buggy-batch/evaluation/case-inputs/"
                 "20261030-case-inputs-v1/index.host-only.json")
DEFAULT_OUTPUT = (ROOT / "experiments/11-actaint-buggy-batch/results/"
                  "judge-cost-pilot-v1-preparation/selection.json")
SEED = 11032026
REPORT_STRATUM_SIZES = {"small": 30, "medium": 30, "large": 30}
SAMPLE_ALLOCATION = {"small": 3, "medium": 3, "large": 2}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def _relative(value: Any, label: str) -> PurePosixPath:
    _require(isinstance(value, str) and value and "\\" not in value,
             f"{label} must be a canonical relative POSIX path")
    path = PurePosixPath(value)
    _require(not path.is_absolute() and ".." not in path.parts and "." not in path.parts
             and path.as_posix() == value, f"Invalid {label}")
    return path


def _prepared_dir(index_path: Path, row: dict) -> Path:
    rel = _relative(row.get("prepared"), "prepared path")
    candidate = index_path.parent / rel.as_posix()
    _require(not candidate.is_symlink(), "Prepared case cannot be a symlink")
    path = candidate.resolve(strict=True)
    path.relative_to(index_path.parent.resolve())
    _require(path.is_dir() and not path.is_symlink(), "Prepared case must be a real directory")
    return path


def _report_features(index_path: Path, row: dict) -> dict:
    prepared_dir = _prepared_dir(index_path, row)
    prepared_meta = prepared_dir / "prepared.json"
    _require(prepared_meta.is_file() and not prepared_meta.is_symlink(),
             "Missing prepared case snapshot")
    _require(_sha(prepared_meta.read_bytes()) == row.get("prepared_sha256"),
             f"Prepared snapshot hash mismatch: {row.get('sample_id')}")
    metadata = json.loads(prepared_meta.read_text(encoding="utf-8"))
    bundle_path = prepared_dir / "bundle.json"
    _require(bundle_path.is_file() and not bundle_path.is_symlink(), "Missing prepared bundle")
    _require(_sha(bundle_path.read_bytes()) == metadata.get("files_sha256", {}).get("bundle.json"),
             "Prepared bundle hash mismatch")
    # Selectively extract report text and kinds. Ground-truth fields are not
    # consumed by this feature extraction or by the sampling algorithm.
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    blocks = bundle.get("report_blocks")
    _require(isinstance(blocks, list), "Prepared bundle report_blocks must be a list")
    _require(len(blocks) == row.get("report_block_count"),
             f"Report block count differs from frozen index: {row.get('sample_id')}")
    texts = []
    tx_origin_blocks = 0
    for block in blocks:
        _require(isinstance(block, dict) and isinstance(block.get("text"), str),
                 "Malformed report block")
        texts.append(block["text"])
        if block.get("kind") == "tx_origin_final":
            tx_origin_blocks += 1
    return {"report_block_count": len(blocks),
            "report_chars": sum(len(text) for text in texts),
            "tx_origin_block_count": tx_origin_blocks,
            "screen_source_count": row.get("screen_source_count"),
            "root_count": row.get("root_count")}


def select(index_path: Path, *, seed: int = SEED) -> dict:
    """Build the 2-empty + 8-report stratified, coverage-adjusted pilot manifest."""
    index_path = Path(index_path).resolve(strict=True)
    index = json.loads(index_path.read_text(encoding="utf-8"))
    _require(index.get("schema_version") == 1 and index.get("host_only") is True
             and index.get("protocol_id") == "actaint-case-inputs-v1",
             "Unsupported frozen case-input index")
    frame = index.get("cases")
    _require(isinstance(frame, list) and len(frame) == 120, "Expected the frozen 120-case frame")
    ids = [row.get("case_id") for row in frame]
    samples = [row.get("sample_id") for row in frame]
    _require(len(set(ids)) == len(ids) and len(set(samples)) == len(samples),
             "Duplicate case/sample in frozen frame")
    features = []
    for row in frame:
        _require(isinstance(row, dict) and isinstance(row.get("case_id"), str)
                 and isinstance(row.get("sample_id"), str), "Malformed frozen case row")
        _require(type(row.get("root_count")) is int and row["root_count"] > 0
                 and type(row.get("screen_source_count")) is int and row["screen_source_count"] > 0,
                 "Invalid source/root count")
        values = _report_features(index_path, row)
        features.append({"case_id": row["case_id"], "sample_id": row["sample_id"],
            "prepared_sha256": row["prepared_sha256"], **values,
            "prepared": row["prepared"]})

    empty = [row for row in features if row["report_block_count"] == 0]
    nonempty = sorted((row for row in features if row["report_block_count"] > 0),
                      key=lambda row: (row["report_chars"], row["case_id"]))
    _require(len(empty) == 30 and len(nonempty) == 90,
             "Expected 30 empty and 90 nonempty cases")
    small, medium, large = (nonempty[:30], nonempty[30:60], nonempty[60:])
    strata = {"empty": sorted(empty, key=lambda row: row["case_id"]),
              "small": small, "medium": medium, "large": large}
    rng = random.Random(seed)
    chosen: dict[str, list[dict]] = {
        "empty": rng.sample(strata["empty"], 2),
        "small": rng.sample(sorted(small, key=lambda row: row["case_id"]), 3),
        "medium": rng.sample(sorted(medium, key=lambda row: row["case_id"]), 3),
        "large": rng.sample(sorted(large, key=lambda row: row["case_id"]), 2),
    }

    weights = {"empty": 30 / 2, "small": 30 / 3, "medium": 30 / 3, "large": 30 / 2}
    selected = []
    for stratum_name in ("empty", "small", "medium", "large"):
        for row in sorted(chosen[stratum_name], key=lambda item: item["case_id"]):
            nonempty_case = row["report_block_count"] > 0
            index_row = next(item for item in frame if item["case_id"] == row["case_id"])
            gt_count = (index_row.get("gt_readiness") or {}).get("accepted", 0) if nonempty_case else 0
            _require(type(gt_count) is int and gt_count >= 0,
                     "Invalid accepted GT count for task accounting")
            base_tasks = (2 * gt_count + 1 + 1) if nonempty_case and gt_count else 0
            inclusion_probability = len(chosen[stratum_name]) / len(strata[stratum_name])
            selected.append({
                "case_id": row["case_id"], "sample_id": row["sample_id"],
                "prepared": row["prepared"], "prepared_sha256": row["prepared_sha256"],
                "stratum": stratum_name, "sample_role": "stratified_random",
                "population_n": len(strata[stratum_name]),
                "sample_n": len(chosen[stratum_name]),
                "nominal_expansion_weight": weights[stratum_name],
                "inclusion_probability": inclusion_probability,
                "horvitz_thompson_weight": 1 / inclusion_probability,
                "report_block_count": row["report_block_count"],
                "report_chars": row["report_chars"],
                "screen_source_count": row["screen_source_count"],
                "root_count": row["root_count"],
                "tx_origin_block_count": row["tx_origin_block_count"],
                "admitted_gt_count_for_task_estimate": gt_count,
                "estimated_base_tasks": base_tasks,
            })

    nonempty_selected = [row for row in selected if row["report_block_count"] > 0]
    base_tasks = sum(row["estimated_base_tasks"] for row in selected)
    tx_nonempty_count = sum(row["tx_origin_block_count"] > 0 for row in nonempty_selected)
    return {
        "schema_version": 1,
        "protocol_id": "actaint-judge-cost-pilot-v1",
        "inference_authorized": False,
        "input_index": (index_path.relative_to(ROOT).as_posix()
                        if index_path.is_relative_to(ROOT) else index_path.as_posix()),
        "input_index_sha256": _sha(index_path.read_bytes()),
        "frame": {"case_count": 120, "empty_report_cases": 30, "nonempty_report_cases": 90},
        "selection": {
            "seed": seed, "algorithm": "report_char_sorted_tertiles_then_fixed_seed_stratified_sample",
            "report_chars": "sum of Python Unicode code-point lengths across original report_blocks[].text",
            "tertiles": {name: {"population_n": len(strata[name]),
                "min_report_chars": min(row["report_chars"] for row in strata[name]),
                "max_report_chars": max(row["report_chars"] for row in strata[name])}
                for name in ("small", "medium", "large")},
            "allocation": {"empty": 2, **SAMPLE_ALLOCATION},
            "weights": {name: {"population_n": len(strata[name]),
                               "sample_n": len(chosen[name]), "nominal_expansion_weight": weights[name]}
                        for name in ("empty", "small", "medium", "large")},
            "estimator_status": "Simple stratified random sample; expansion weights N_h/n_h are design-based for the stated strata",
            "features_used_for_selection": ["report_block_count", "report_chars"],
            "features_recorded_for_coverage_only": ["screen_source_count", "root_count"],
            "ground_truth_used_for_selection": False,
        },
        "sample": selected,
        "coverage": {
            "selected_case_count": len(selected),
            "selected_empty_count": sum(row["report_block_count"] == 0 for row in selected),
            "selected_nonempty_count": len(nonempty_selected),
            "multi_root_case_count": sum(row["root_count"] > 1 for row in selected),
            "multi_root_nonempty_case_count": sum(row["root_count"] > 1 for row in nonempty_selected),
            "tx_origin_case_count": sum(row["tx_origin_block_count"] > 0 for row in selected),
            "tx_origin_nonempty_case_count": tx_nonempty_count,
            "max_screen_source_count_all_selected": max(row["screen_source_count"] for row in selected),
            "max_screen_source_count_nonempty_selected": max(row["screen_source_count"] for row in nonempty_selected),
            "coverage_limitations": ("No selected nonempty case contains a tx_origin report; this pilot cannot estimate its separate screen cost."
                                     if not tx_nonempty_count
                                     else "tx_origin report coverage is descriptive and not separately powered."),
        },
        "task_estimate": {
            "nonempty_case_base_tasks": "2 * admitted GT + normalize + possible align; one admitted GT per selected nonempty case",
            "empty_case_base_tasks": 0,
            "selected_nonempty_cases": len(nonempty_selected),
            "base_tasks": base_tasks,
            "proposed_total_budget": 60,
            "remaining_for_screen_tasks": 60 - base_tasks,
            "budget_assessment": (f"60 covers base tasks plus up to {60-base_tasks} unmatched-finding screen tasks; sufficiency depends on actual screen count, which is unknown before inference."),
            "all_30_empty_cases": "remain in the frozen evaluation frame; they can be handled as zero-model-task cases in offline accounting, but only the selected two enter this pilot evaluation.",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=DEFAULT_INDEX)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    result = select(args.index, seed=args.seed)
    output = args.output.resolve()
    _require(not output.exists() and not output.is_symlink(), "Selection output already exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"output": output.relative_to(ROOT).as_posix(),
                      "selected_case_count": len(result["sample"]),
                      "base_tasks": result["task_estimate"]["base_tasks"],
                      "inference_authorized": False}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
