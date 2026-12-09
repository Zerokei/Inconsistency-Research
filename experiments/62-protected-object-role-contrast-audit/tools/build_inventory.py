#!/usr/bin/env python3
"""Build the frozen 173-finding evaluation inventory for experiment 62."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/62-protected-object-role-contrast-audit"
CONFIG = EXP / "config/audit-v1.json"
OUTPUT = EXP / "results/gt-inventory-v1.json"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def write_json(path: Path, value: Any, *, check: bool) -> None:
    encoded = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if check:
        if not path.exists() or path.read_text(encoding="utf-8") != encoded:
            raise SystemExit(f"stale generated file: {relative(path)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(encoded, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    config = load_json(CONFIG)
    manifest_path = ROOT / config["dataset_manifest"]["path"]
    semantic_path = ROOT / config["semantic_preclassification"]["path"]
    if sha256(manifest_path) != config["dataset_manifest"]["sha256"]:
        raise SystemExit("dataset manifest hash mismatch")
    if sha256(semantic_path) != config["semantic_preclassification"]["sha256"]:
        raise SystemExit("semantic preclassification hash mismatch")

    manifest = load_json(manifest_path)
    semantic = load_json(semantic_path)
    if manifest["registry_version"] != config["registry_version"]:
        raise SystemExit("registry version mismatch")
    if manifest["evaluation_references"]["findings"] != len(semantic["records"]):
        raise SystemExit("finding denominator mismatch")

    manifest_cases = {
        row["case_id"]: row for row in manifest["cases"] if row["status"] == "classified"
    }
    rows: list[dict[str, Any]] = []
    identities: set[tuple[str, str]] = set()
    for record in semantic["records"]:
        identity = (record["case_id"], record["finding_id"])
        if identity in identities:
            raise SystemExit(f"duplicate finding identity: {identity}")
        identities.add(identity)
        case = manifest_cases.get(record["case_id"])
        if case is None:
            raise SystemExit(f"missing classified case: {record['case_id']}")
        reference_path = (
            ROOT
            / case["directory"]
            / "description/assets/evaluation-reference.json"
        )
        reference = load_json(reference_path)
        findings = [row for row in reference["findings"] if row["id"] == record["finding_id"]]
        if len(findings) != 1:
            raise SystemExit(f"reference finding mismatch: {identity}")
        finding = findings[0]
        source_refs = []
        for location in finding.get("locations", []):
            source_refs.append({
                "path": location["path"],
                "contract": location.get("contract"),
                "function": location.get("function"),
                "start_line": location["start_line"],
                "end_line": location["end_line"],
                "role": location.get("role"),
            })
        source_evidence = []
        for evidence in finding.get("evidence", []):
            if evidence.get("kind") != "source":
                continue
            source_evidence.append({
                "evidence_id": evidence["id"],
                "path": evidence["path"],
                "sha256": evidence["sha256"],
                "start_line": evidence["start_line"],
                "end_line": evidence["end_line"],
                "supports": evidence.get("supports", []),
            })
        rows.append({
            "ordinal": record["ordinal"],
            "identity": {"case_id": record["case_id"], "finding_id": record["finding_id"]},
            "legacy_semantics": {
                "primary": record["primary"],
                "secondary": record["secondary"],
                "control_direction": record["control_direction"],
                "confidence": record["confidence"],
            },
            "formalization_seed": {
                "protected_object": record["protected_state_or_effect"],
                "expected_controller": record["rightful_controller"],
                "expected_authorization_basis": record["authorization_basis"],
                "observed_effective_actor": record["effective_actor"],
                "transition": record["concrete_effect"],
            },
            "reference": {
                "path": relative(reference_path),
                "sha256": sha256(reference_path),
                "revision": reference["revision"],
                "description": finding["description"],
                "source_refs": source_refs,
                "source_evidence": source_evidence,
                "qualifications": finding.get("qualifications", []),
                "review": finding.get("review"),
            },
        })

    ordinals = [row["ordinal"] for row in rows]
    if ordinals != list(range(1, len(rows) + 1)):
        raise SystemExit("ordinals are not contiguous")
    bundle = {
        "schema_version": "protected-object-role-contrast-gt-inventory-v1",
        "registry_version": manifest["registry_version"],
        "dataset_manifest": {"path": relative(manifest_path), "sha256": sha256(manifest_path)},
        "semantic_preclassification": {"path": relative(semantic_path), "sha256": sha256(semantic_path)},
        "finding_count": len(rows),
        "records": rows,
    }
    write_json(OUTPUT, bundle, check=args.check)
    print(json.dumps({"findings": len(rows), "output": relative(OUTPUT)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
