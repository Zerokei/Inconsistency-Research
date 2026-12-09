#!/usr/bin/env python3
"""Repair raw metadata coverage from the frozen pre-migration archive only."""
from __future__ import annotations

import hashlib
import json
import tarfile
from collections import defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
ARCHIVE = ROOT / "misc/archives/datasets-before-flat-20261029.tar.gz"
MANIFEST = ROOT / "datasets/manifest.json"
REPORT = ROOT / "misc/planning/datasets-flat-2026-10-29/raw-metadata-coverage.json"


def read_archive_json(tar: tarfile.TarFile, member: str) -> Any:
    f = tar.extractfile(member)
    if f is None:
        raise FileNotFoundError(member)
    return json.loads(f.read())


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize_address(value: Any) -> str:
    return str(value or "").strip().lower()


def as_rows(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [row for row in value if isinstance(row, dict)]
    return []


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    with tarfile.open(ARCHIVE, "r:gz") as tar:
        c4_rows = read_archive_json(tar, "datasets/raw/2021-2024/metadata/code4rena.json")
        dhc_rows = read_archive_json(tar, "datasets/raw/2021-2024/metadata/defi_hack_labs_cves.json")

    c4_by_no = {int(r["No."]): r for r in c4_rows if isinstance(r, dict) and str(r.get("No.", "")).isdigit()}
    dhc_by_no = {int(r["No."]): r for r in dhc_rows if isinstance(r, dict) and str(r.get("No.", "")).isdigit()}
    dhc_by_address: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in dhc_rows:
        dhc_by_address[normalize_address(row.get("address"))].append(row)

    cases = manifest["cases"]
    metadata_by_case: dict[str, dict[str, Any]] = {}
    for case in cases:
        path = ROOT / case["case_json"]
        metadata_by_case[case["case_id"]] = json.loads(path.read_text(encoding="utf-8"))

    # Resolve each case's exact Code4rena metadata rows using catalog.metadataRows,
    # rather than attaching every row from a shared audit slug.
    changed_cases: set[str] = set()
    mapped_c4_rows: set[int] = set()
    for case in cases:
        if case.get("dataset") != "Code4rena":
            continue
        cid = case["case_id"]
        source_records = metadata_by_case[cid].setdefault("source_records", {})
        numbers = sorted({
            number
            for entry in source_records.get("catalog_entries", [])
            for number in entry.get("metadataRows", [])
            if isinstance(number, int)
        })
        if not numbers:
            raise ValueError(f"Code4rena case {cid} has no catalog.metadataRows identity")
        absent = [number for number in numbers if number not in c4_by_no]
        if absent:
            raise ValueError(f"Code4rena case {cid} points to missing raw metadata rows {absent}")
        mapped_c4_rows.update(numbers)
        expected_rows = [c4_by_no[number] for number in numbers]
        old_rows = as_rows(source_records.get("raw_metadata"))
        if old_rows != expected_rows:
            source_records["raw_metadata"] = expected_rows
            changed_cases.add(cid)
    unmapped_c4 = sorted(set(c4_by_no) - mapped_c4_rows)
    if unmapped_c4:
        raise ValueError(f"Code4rena raw metadata rows are not referenced by catalog.metadataRows: {unmapped_c4}")

    # DHC metadata associates by normalized chain address; whitespace/casing in raw rows is preserved.
    for case in cases:
        if case.get("dataset") != "DeFiHackLabsCVEs":
            continue
        cid = case["case_id"]
        meta = metadata_by_case[cid]
        source_records = meta.setdefault("source_records", {})
        existing_value = source_records.get("raw_metadata")
        existing = as_rows(existing_value)
        audit = str(meta.get("audit", ""))
        address = normalize_address(audit.rsplit("@", 1)[-1]) if "@" in audit else ""
        candidates = dhc_by_address.get(address, [])
        if len(candidates) > 1:
            # If a case already names the exact row number, prefer that identity.
            existing_nos = {r.get("No.") for r in existing}
            preferred = [r for r in candidates if r.get("No.") in existing_nos]
            candidates = preferred if len(preferred) == 1 else candidates
        if candidates:
            for row in candidates:
                if not any(x.get("No.") == row.get("No.") for x in existing):
                    existing.append(row)
                    changed_cases.add(cid)
        if not isinstance(existing_value, list):
            changed_cases.add(cid)
        source_records["raw_metadata"] = existing

    # Validate full table coverage and retain an explicit row-to-case index.
    coverage: dict[str, Any] = {}
    for dataset, raw_by_no in (("Code4rena", c4_by_no), ("DeFiHackLabsCVEs", dhc_by_no)):
        row_cases: dict[int, set[str]] = defaultdict(set)
        for case in cases:
            if case.get("dataset") != dataset:
                continue
            meta = metadata_by_case[case["case_id"]]
            for row in as_rows(meta.get("source_records", {}).get("raw_metadata")):
                number = row.get("No.")
                if isinstance(number, int):
                    row_cases[number].add(case["case_id"])
        expected = set(raw_by_no)
        covered = set(row_cases)
        missing = sorted(expected - covered)
        out_of_scope = sorted(covered - expected)
        if missing or out_of_scope:
            raise ValueError(f"{dataset} coverage incomplete: missing={missing}, out_of_scope={out_of_scope}")
        coverage[dataset] = {
            "raw_row_count": len(raw_by_no),
            "covered_row_count": len(covered),
            "missing_no": missing,
            "out_of_scope_no": out_of_scope,
            "rows": [{"No.": no, "case_ids": sorted(row_cases[no])} for no in sorted(expected)],
        }

    # Only raw_metadata and its manifest metadata hash fields are written.
    for cid in sorted(changed_cases):
        case = next(c for c in cases if c["case_id"] == cid)
        path = ROOT / case["case_json"]
        write_json(path, metadata_by_case[cid])
        digest = checksum(path)
        case["metadata_sha256"] = digest
        case["case_json_sha256"] = digest
    for case in cases:
        if "case_json_sha256" not in case:
            case["case_json_sha256"] = case.get("metadata_sha256")

    write_json(MANIFEST, manifest)
    write_json(REPORT, {
        "schema_version": 1,
        "source_archive": str(ARCHIVE.relative_to(ROOT)),
        "source_files": {
            "Code4rena": "datasets/raw/2021-2024/metadata/code4rena.json",
            "DeFiHackLabsCVEs": "datasets/raw/2021-2024/metadata/defi_hack_labs_cves.json",
        },
        "coverage": coverage,
        "changed_case_count": len(changed_cases),
        "changed_case_ids": sorted(changed_cases),
        "normalized_metadata_only_dhc_records_to_arrays": True,
        "note": "Raw metadata only; no classification HTML, source files, or case labels changed.",
    })
    print(json.dumps({"coverage": {k: {"raw_row_count": v["raw_row_count"], "covered_row_count": v["covered_row_count"], "missing_no": v["missing_no"]} for k, v in coverage.items()}, "changed_case_count": len(changed_cases)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
