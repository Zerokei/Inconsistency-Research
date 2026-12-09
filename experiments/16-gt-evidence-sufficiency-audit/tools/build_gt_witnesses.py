#!/usr/bin/env python3
"""Build a source-verified GT witness inventory from frozen evaluation references."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--manifest", type=Path, default=Path("datasets/manifest.json"))
    parser.add_argument(
        "--selection",
        type=Path,
        default=Path("experiments/15-authorization-path-representation-v2/selection/additional-26-v1.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("experiments/16-gt-evidence-sufficiency-audit/oracle/gt-witnesses-v1.json"),
    )
    return parser.parse_args()


def normalized_quote(lines: list[str], start: int, end: int) -> str:
    return "\n".join(lines[start - 1 : end]).strip()


def main() -> None:
    args = parse_args()
    root = args.repo_root.resolve()
    manifest_path = (root / args.manifest).resolve()
    selection_path = (root / args.selection).resolve()
    output_path = (root / args.output).resolve()
    manifest = load_json(manifest_path)
    selection = load_json(selection_path)
    cases = {case["case_id"]: case for case in manifest["cases"]}

    samples: list[dict[str, Any]] = []
    for selected in selection["samples"]:
        case = cases[selected["case_id"]]
        case_dir = root / case["directory"]
        reference_path = case_dir / "description/assets/evaluation-reference.json"
        reference = load_json(reference_path)
        matches = [finding for finding in reference["findings"] if finding["id"] == selected["finding_id"]]
        if len(matches) != 1:
            raise ValueError(
                f"{selected['sample_id']}: finding {selected['finding_id']!r} resolved to {len(matches)} entries"
            )
        finding = matches[0]
        source_by_relative: dict[str, dict[str, Any]] = {}
        for source in case["source_files"]:
            relative = str(Path(source["path"]).relative_to(case["directory"]))
            source_by_relative[relative] = source

        anchors: list[dict[str, Any]] = []
        for evidence in finding.get("evidence", []):
            if evidence.get("kind") != "source":
                continue
            relative_path = evidence["path"]
            if not relative_path.startswith("buggy/"):
                continue
            source_path = case_dir / relative_path
            if not source_path.is_file():
                raise FileNotFoundError(f"{selected['sample_id']}: missing witness source {source_path}")
            actual_sha = sha256_file(source_path)
            if actual_sha != evidence["sha256"]:
                raise ValueError(f"{selected['sample_id']}: source hash mismatch for {relative_path}")
            source_record = source_by_relative.get(relative_path)
            if source_record is None:
                raise ValueError(f"{selected['sample_id']}: witness source is not registered: {relative_path}")
            lines = source_path.read_text(encoding="utf-8").splitlines()
            actual_quote = normalized_quote(lines, evidence["start_line"], evidence["end_line"])
            expected_quote = evidence["quote"].strip()
            if actual_quote != expected_quote:
                raise ValueError(
                    f"{selected['sample_id']}: quote mismatch for {relative_path}:"
                    f"{evidence['start_line']}-{evidence['end_line']}"
                )
            flags = source_record.get("source_flags") or []
            anchors.append(
                {
                    "id": f"{selected['sample_id']}:{evidence['id']}",
                    "evidence_id": evidence["id"],
                    "path": source_record["path"],
                    "sha256": actual_sha,
                    "line_start": evidence["start_line"],
                    "line_end": evidence["end_line"],
                    "quote_sha256": sha256_bytes(expected_quote.encode("utf-8")),
                    "supports": evidence.get("supports") or ["source_context"],
                    "source_provenance": source_record.get("source_provenance"),
                    "source_flags": flags,
                    "required": "public-reproduction" not in flags,
                }
            )
        if not anchors:
            raise ValueError(f"{selected['sample_id']}: no registered source anchors")
        review = finding.get("review") or {}
        samples.append(
            {
                "sample_id": selected["sample_id"],
                "split": selected["split"],
                "case_id": selected["case_id"],
                "finding_id": selected["finding_id"],
                "summary": finding["description"],
                "review_status": review.get("status"),
                "anchors": anchors,
                "evidence_ceiling": finding.get("qualifications") or [],
            }
        )

    result = {
        "schema_version": 1,
        "manifest": {
            "path": str(manifest_path.relative_to(root)),
            "sha256": sha256_file(manifest_path),
            "registry_version": manifest["registry_version"],
        },
        "selection": {
            "path": str(selection_path.relative_to(root)),
            "sha256": sha256_file(selection_path),
        },
        "samples": samples,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(canonical_bytes(result))
    print(json.dumps({"output": str(output_path), "samples": len(samples)}, sort_keys=True))


if __name__ == "__main__":
    main()

