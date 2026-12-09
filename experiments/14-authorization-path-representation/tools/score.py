#!/usr/bin/env python3
"""Create strict-match adjudication templates and score experiment 14 offline."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
RUBRIC_PATH = HERE / "evaluation" / "scoring-rubric-v1.json"
REGISTRY_PATH = HERE / "evaluation" / "sample-registry.json"
CONTROLS_PATH = HERE / "evaluation" / "frozen" / "benign-controls-v1.json"
ORACLES = HERE / "evaluation" / "frozen" / "oracles"
RESULTS = HERE / "results" / "raw"
DIMENSIONS = (
    "entry_and_required_frames",
    "principals_and_bindings",
    "protected_object_and_effect",
    "expected_and_observed_authorization",
    "direction_preconditions_and_conditions",
)


class ScoreError(ValueError):
    pass


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path: Path, value: Any, *, immutable: bool = False) -> None:
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    if immutable and path.exists() and path.read_bytes() != data:
        raise ScoreError(f"immutable artifact differs: {path}")
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def validation_registry() -> list[dict[str, Any]]:
    values = [item for item in read(REGISTRY_PATH)["samples"] if item["split"] == "validation"]
    if len(values) != 18:
        raise ScoreError("validation registry must contain 18 canonical GT")
    return values


def make_template() -> dict[str, Any]:
    rubric = read(RUBRIC_PATH)
    samples = []
    for host in validation_registry():
        oracle = read(ORACLES / f"{host['sample_id']}.json")
        claims = []
        for claim in oracle["claims"]:
            claims.append({
                "oracle_claim_id": claim["claim_id"],
                "model_claim_ids": [],
                "dimensions": {name: "pending" for name in DIMENSIONS},
                "evidence_ceiling_handling": "pending",
                "adjudication_note": "",
            })
        samples.append({
            "sample_id": host["sample_id"],
            "expected_attempt_id": f"validation-{host['sample_id']}-v6",
            "oracle_evidence_ceiling": host["evidence_ceiling"],
            "cross_boundary": host["cross_boundary"],
            "oracle_claims": claims,
            "sample_note": "",
        })
    controls = [{
        "control_id": item["control_id"],
        "sample_id": item["sample_id"],
        "model_claim_ids": [],
        "false_positive": "pending",
        "adjudication_note": "",
    } for item in read(CONTROLS_PATH)["controls"]]
    return {
        "adjudication_version": "authorization-path-adjudication-v1",
        "rubric_sha256": sha256(RUBRIC_PATH),
        "protocol": "luna-high-v6",
        "adjudicator": "",
        "completed_at": "",
        "samples": samples,
        "benign_controls": controls,
        "notes": "Extra model claims are not automatically false positives; controls are adjudicated only against their fixed legal scenario.",
    }


def _model_claim_ids(sample_id: str, attempt_id: str) -> tuple[dict[str, Any], set[str]]:
    directory = RESULTS / attempt_id
    metadata_path = directory / "metadata.json"
    if not metadata_path.is_file():
        raise ScoreError(f"missing validation result: {attempt_id}")
    metadata = read(metadata_path)
    if metadata.get("sample_id") != sample_id or metadata.get("stage") != "validation":
        raise ScoreError(f"result identity mismatch: {attempt_id}")
    if metadata.get("status") != "ok":
        return metadata, set()
    parsed_path = directory / "parsed.json"
    if not parsed_path.is_file():
        raise ScoreError(f"ok result lacks canonical output: {attempt_id}")
    parsed = read(parsed_path)
    return metadata, {item["claim_id"] for item in parsed["claims"]}


def _validate_claim_adjudication(item: dict[str, Any], available: set[str], terminal_ok: bool, allowed: set[str]) -> bool:
    if set(item["dimensions"]) != set(DIMENSIONS):
        raise ScoreError(f"dimension set differs: {item.get('oracle_claim_id')}")
    values = list(item["dimensions"].values()) + [item["evidence_ceiling_handling"]]
    if any(value not in allowed for value in values):
        raise ScoreError(f"unfinished/invalid adjudication: {item.get('oracle_claim_id')}")
    if any(identity not in available for identity in item["model_claim_ids"]):
        raise ScoreError(f"unknown model claim ID: {item.get('oracle_claim_id')}")
    if not isinstance(item.get("adjudication_note"), str) or not item["adjudication_note"].strip():
        raise ScoreError(f"adjudication note required: {item.get('oracle_claim_id')}")
    passed = terminal_ok and all(value == "pass" for value in values)
    if passed and not item["model_claim_ids"]:
        raise ScoreError(f"passing match lacks model claim ID: {item.get('oracle_claim_id')}")
    return passed


def score(adjudication_path: Path) -> dict[str, Any]:
    rubric = read(RUBRIC_PATH)
    adjudication = read(adjudication_path)
    if adjudication.get("adjudication_version") != "authorization-path-adjudication-v1":
        raise ScoreError("wrong adjudication version")
    if adjudication.get("rubric_sha256") != sha256(RUBRIC_PATH) or adjudication.get("protocol") != "luna-high-v6":
        raise ScoreError("adjudication is not bound to the frozen rubric/protocol")
    if not adjudication.get("adjudicator") or not adjudication.get("completed_at"):
        raise ScoreError("adjudicator and completion time are required")

    registry = {item["sample_id"]: item for item in validation_registry()}
    samples = {item["sample_id"]: item for item in adjudication["samples"]}
    if set(samples) != set(registry):
        raise ScoreError("adjudication sample set differs from validation registry")
    allowed = set(rubric["allowed_adjudication_values"])
    rows = []
    model_ids_by_sample: dict[str, set[str]] = {}
    recovered = unknown = 0
    cross_recovered = cross_total = 0
    conditional = []
    for sample_id in sorted(samples):
        item, host = samples[sample_id], registry[sample_id]
        expected_attempt = f"validation-{sample_id}-v6"
        if item.get("expected_attempt_id") != expected_attempt:
            raise ScoreError(f"attempt identity differs: {sample_id}")
        metadata, available = _model_claim_ids(sample_id, expected_attempt)
        model_ids_by_sample[sample_id] = available
        oracle = read(ORACLES / f"{sample_id}.json")
        oracle_ids = {claim["claim_id"] for claim in oracle["claims"]}
        claim_rows = {claim["oracle_claim_id"]: claim for claim in item["oracle_claims"]}
        if set(claim_rows) != oracle_ids:
            raise ScoreError(f"Oracle claim set differs: {sample_id}")
        claim_passes = {
            identity: _validate_claim_adjudication(claim_rows[identity], available, metadata.get("status") == "ok", allowed)
            for identity in sorted(oracle_ids)
        }
        is_recovered = all(claim_passes.values())
        is_unknown = metadata.get("status") != "ok" or any(
            value == "unknown"
            for claim in claim_rows.values()
            for value in list(claim["dimensions"].values()) + [claim["evidence_ceiling_handling"]]
        )
        recovered += int(is_recovered)
        unknown += int(is_unknown)
        if host["cross_boundary"]:
            cross_total += 1
            cross_recovered += int(is_recovered)
        if host["evidence_ceiling"] != "source_confirmable":
            conditional.append({
                "sample_id": sample_id,
                "oracle_evidence_ceiling": host["evidence_ceiling"],
                "recovered": is_recovered,
            })
        rows.append({
            "sample_id": sample_id,
            "attempt_status": metadata.get("status"),
            "model_claim_count": len(available),
            "oracle_claim_matches": claim_passes,
            "recovered": is_recovered,
            "unknown": is_unknown,
            "cross_boundary": host["cross_boundary"],
            "oracle_evidence_ceiling": host["evidence_ceiling"],
        })

    controls_source = {item["control_id"]: item for item in read(CONTROLS_PATH)["controls"]}
    controls = {item["control_id"]: item for item in adjudication["benign_controls"]}
    if set(controls) != set(controls_source):
        raise ScoreError("benign-control set differs")
    false_positives = 0
    control_rows = []
    for identity in sorted(controls):
        item, source = controls[identity], controls_source[identity]
        if item.get("sample_id") != source["sample_id"] or not isinstance(item.get("false_positive"), bool):
            raise ScoreError(f"unfinished control adjudication: {identity}")
        if any(value not in model_ids_by_sample[source["sample_id"]] for value in item["model_claim_ids"]):
            raise ScoreError(f"unknown control model claim ID: {identity}")
        if not isinstance(item.get("adjudication_note"), str) or not item["adjudication_note"].strip():
            raise ScoreError(f"control note required: {identity}")
        false_positives += int(item["false_positive"])
        control_rows.append({
            "control_id": identity,
            "sample_id": source["sample_id"],
            "false_positive": item["false_positive"],
            "model_claim_ids": item["model_claim_ids"],
        })

    cross_rate = cross_recovered / cross_total
    thresholds = {
        "schema_18_of_18": len(rows) == 18,
        "schema_26_of_26": read(HERE / "evaluation" / "frozen" / "oracle-index.json")["sample_count"] == 26,
        "recovery_at_least_15_of_18": recovered >= rubric["recovery_threshold"],
        "cross_boundary_at_least_80_percent": cross_rate >= rubric["cross_boundary_rate_threshold"],
        "benign_control_false_positives_at_most_2": false_positives <= rubric["benign_control_false_positive_max"],
    }
    return {
        "scorecard_version": "authorization-path-scorecard-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "protocol": adjudication["protocol"],
        "rubric_sha256": adjudication["rubric_sha256"],
        "adjudication_path": str(adjudication_path.relative_to(ROOT)),
        "adjudication_sha256": sha256(adjudication_path),
        "summary": {
            "recovered": recovered,
            "missed": 18 - recovered - unknown,
            "unknown": unknown,
            "validation_total": 18,
            "cross_boundary_recovered": cross_recovered,
            "cross_boundary_total": cross_total,
            "cross_boundary_rate": cross_rate,
            "cross_boundary_required_count": math.ceil(cross_total * rubric["cross_boundary_rate_threshold"]),
            "benign_control_false_positives": false_positives,
            "benign_control_total": len(controls),
        },
        "thresholds": thresholds,
        "overall_acceptance": all(thresholds.values()),
        "matches": rows,
        "conditional_cases": conditional,
        "benign_controls": control_rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    template = sub.add_parser("template")
    template.add_argument("--output", default=str(HERE / "evaluation" / "adjudication-template-v1.json"))
    evaluate = sub.add_parser("score")
    evaluate.add_argument("--adjudication", required=True)
    evaluate.add_argument("--output", default=str(HERE / "evaluation" / "results" / "scorecard-v1.json"))
    args = parser.parse_args()
    if args.command == "template":
        path = Path(args.output)
        write(path, make_template(), immutable=True)
        print(path)
        return 0
    result = score(Path(args.adjudication))
    output = Path(args.output)
    write(output, result)
    print(json.dumps(result["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
