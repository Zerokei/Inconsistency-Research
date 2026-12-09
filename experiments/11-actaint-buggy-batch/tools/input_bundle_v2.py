#!/usr/bin/env python3
"""Prepare and validate host-side neutral ACTaint source bundles.

Only manifest-listed Solidity files under datasets/test_cases/*/buggy are copied.
The complete dataset manifest and the reversible case/source map stay outside
the detector-visible ``inputs`` tree.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import sys
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any


sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "misc/dataset-workbench"))
from source_target_scope import require_scope_coverage

EXPECTED_CASES = 120
SCHEMA_VERSION = 2
OPAQUE_ALIAS_RE = re.compile(r"sample-[0-9a-f]{20}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
# A path containing these tokens can reveal the label or finding identity.
LABEL_WORD_RE = re.compile(r"(?i)(?:buggy|fixed|vuln|finding)")
FINDING_ID_RE = re.compile(
    r"(?i)(?<![a-z0-9])(?:H|M|L|QA|G|I|V)-\d{1,3}(?!\d)"
)
IMPORT_RE = re.compile(
    r"(?m)^\s*import\s+(?:[^;]*?\s+from\s+)?[\"']([^\"']+)[\"'][^;]*;"
)


class BundleError(ValueError):
    """Raised when the dataset or a prepared bundle violates the protocol."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_manifest(manifest_path: Path) -> tuple[bytes, dict[str, Any]]:
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise BundleError(f"Manifest is missing or is a symlink: {manifest_path}")
    payload = manifest_path.read_bytes()
    try:
        document = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BundleError(f"Manifest is not valid UTF-8 JSON: {exc}") from exc
    if not isinstance(document, dict) or not isinstance(document.get("cases"), list):
        raise BundleError("Manifest must contain a cases array")
    return payload, document


def _safe_posix_path(value: Any, *, label: str) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value:
        raise BundleError(f"Invalid POSIX path for {label}: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise BundleError(f"Path traversal or non-canonical path for {label}: {value!r}")
    if path.as_posix() != value:
        raise BundleError(f"Non-canonical path for {label}: {value!r}")
    return path


def _reject_symlink_components(root: Path, relative: PurePosixPath) -> Path:
    current = root
    if current.is_symlink():
        raise BundleError(f"Repository root must not be a symlink: {root}")
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise BundleError(f"Symlink is not allowed in source path: {relative}")
    return current


def _case_rows(document: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_dirs: set[str] = set()
    for row in document["cases"]:
        if not isinstance(row, dict):
            continue
        directory_value = row.get("directory")
        if not isinstance(directory_value, str):
            continue
        directory = _safe_posix_path(directory_value, label="case directory")
        if len(directory.parts) != 3 or directory.parts[:2] != (
            "datasets",
            "test_cases",
        ):
            continue
        case_id = row.get("case_id")
        if not isinstance(case_id, str) or not case_id or directory.parts[2] != case_id:
            raise BundleError(f"Case directory and case_id disagree: {directory_value}")
        if case_id in seen_ids or directory_value in seen_dirs:
            raise BundleError(f"Duplicate test case entry: {case_id}")
        seen_ids.add(case_id)
        seen_dirs.add(directory_value)
        rows.append(row)
    if len(rows) != EXPECTED_CASES:
        raise BundleError(
            f"Expected exactly {EXPECTED_CASES} manifest test_cases; found {len(rows)}"
        )
    return rows


def _source_relpath(row: dict[str, Any], source: dict[str, Any]) -> tuple[str, PurePosixPath]:
    case_id = row["case_id"]
    case_dir = _safe_posix_path(row["directory"], label=f"{case_id} directory")
    manifest_path = _safe_posix_path(source.get("path"), label=f"{case_id} source")
    expected_prefix = PurePosixPath(*case_dir.parts, "buggy")
    if manifest_path.parts[: len(expected_prefix.parts)] != expected_prefix.parts:
        raise BundleError(
            f"Source must be under this case's buggy directory ({case_id}): {manifest_path}"
        )
    relative = PurePosixPath(*manifest_path.parts[len(expected_prefix.parts) :])
    if not relative.parts:
        raise BundleError(f"Source path does not name a file: {manifest_path}")
    if LABEL_WORD_RE.search(relative.as_posix()) or FINDING_ID_RE.search(
        relative.as_posix()
    ):
        raise BundleError(
            f"Source-relative path exposes a label/finding token; rename is forbidden: "
            f"{case_id}: {relative.as_posix()}"
        )
    return manifest_path.as_posix(), relative


def _is_public_poc(source: dict[str, Any]) -> bool:
    flags = source.get("source_flags") or []
    if not isinstance(flags, list):
        raise BundleError(f"source_flags must be a list: {source.get('path')}")
    return "public-reproduction" in flags or source.get("source_provenance") == (
        "public-reproduction"
    )


def _audit_imports(
    sources: list[dict[str, Any]],
    source_payloads: dict[str, bytes],
) -> list[dict[str, Any]]:
    """Report text-level import closure without compiling or rewriting source."""
    known_paths = {PurePosixPath(s["relative_path"]).as_posix() for s in sources}

    diagnostics: list[dict[str, Any]] = []
    for source in sources:
        source_name = source["relative_path"]
        text = source_payloads[source["original_path"]].decode("utf-8", "replace")
        for specifier in IMPORT_RE.findall(text):
            kind = "relative" if specifier.startswith(".") else "package_or_rooted"
            resolved: str | None = None
            if kind == "relative":
                candidate = PurePosixPath(source_name).parent.joinpath(specifier)
                stack: list[str] = []
                valid = True
                for part in candidate.parts:
                    if part in {"", "."}:
                        continue
                    if part == "..":
                        if not stack:
                            valid = False
                            break
                        stack.pop()
                    else:
                        stack.append(part)
                normalized = PurePosixPath(*stack).as_posix() if valid else ""
                options = [normalized, f"{normalized}.sol", f"{normalized}/index.sol"]
                resolved = next((p for p in options if p in known_paths), None)
            else:
                options = [specifier, f"{specifier}.sol", f"{specifier}/index.sol"]
                resolved = next((p for p in options if p in known_paths), None)
            diagnostics.append(
                {
                    "source_relative_path": source_name,
                    "specifier": specifier,
                    "kind": kind,
                    "resolved_in_protocol_sources": resolved is not None,
                    "resolved_source_relative_path": resolved,
                }
            )
    return diagnostics


def _collect_inputs(
    repository_root: Path, manifest_document: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, bytes]]:
    rows = _case_rows(manifest_document)
    cases: list[dict[str, Any]] = []
    all_sources: list[dict[str, Any]] = []
    payloads: dict[str, bytes] = {}
    seen_entries: set[tuple[str, str]] = set()

    for row in rows:
        case_id = row["case_id"]
        case_dir = _safe_posix_path(row["directory"], label=f"{case_id} directory")
        source_records = row.get("source_files")
        if not isinstance(source_records, list) or not source_records:
            raise BundleError(f"Case has no registered source_files: {case_id}")
        included: list[dict[str, Any]] = []
        excluded_poc: list[dict[str, Any]] = []
        relative_paths: set[str] = set()
        for source in source_records:
            if not isinstance(source, dict):
                raise BundleError(f"Invalid source record in case {case_id}")
            original_path, relative = _source_relpath(row, source)
            key = (case_id, original_path)
            if key in seen_entries:
                raise BundleError(f"Duplicate source entry: {case_id}: {original_path}")
            seen_entries.add(key)
            relative_name = relative.as_posix()
            if relative_name in relative_paths:
                raise BundleError(
                    f"Duplicate source destination inside {case_id}: {relative_name}"
                )
            relative_paths.add(relative_name)

            digest = source.get("sha256")
            if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
                raise BundleError(f"Invalid manifest SHA-256: {case_id}: {original_path}")
            repo_relative = _safe_posix_path(original_path, label="source path")
            source_path = _reject_symlink_components(repository_root, repo_relative)
            if not source_path.is_file():
                raise BundleError(f"Manifest source file is missing: {original_path}")
            raw = source_path.read_bytes()
            actual_digest = _sha256(raw)
            if actual_digest != digest:
                raise BundleError(
                    f"Source SHA-256 mismatch: {original_path}; expected {digest}, "
                    f"found {actual_digest}"
                )
            if original_path in payloads:
                raise BundleError(f"Duplicate source path in input manifest: {original_path}")
            payloads[original_path] = raw
            try:
                target_scope = require_scope_coverage(raw, source.get("target_scope"))
            except ValueError as exc:
                raise BundleError(str(exc)) from exc
            item = {
                "target_scope": target_scope,
                "original_path": original_path,
                "relative_path": relative_name,
                "sha256": digest,
                "byte_count": len(raw),
                "line_count": source.get("line_count"),
                "source_provenance": source.get("source_provenance"),
                "source_origin": source.get("source_origin"),
                "source_flags": source.get("source_flags") or [],
                "reconstructed": "reconstructed"
                in (source.get("source_flags") or [])
                or source.get("source_provenance") == "reconstructed",
            }
            if _is_public_poc(source):
                excluded_poc.append(item)
            else:
                included.append(item)
                all_sources.append({"case_id": case_id, **item})

        if not included:
            cases.append(
                {
                    "case_id": case_id,
                    "case_directory": case_dir.as_posix(),
                    "opaque_alias": None,
                    "input_status": "omitted_no_non_poc_sources",
                    "sources": [],
                    "excluded_public_poc_sources": excluded_poc,
                    "import_diagnostics": [],
                }
            )
            continue

        case_payloads = {s["original_path"]: payloads[s["original_path"]] for s in included}
        diagnostics = _audit_imports(included, case_payloads)
        alias = "sample-" + secrets.token_hex(10)
        cases.append(
            {
                "case_id": case_id,
                "case_directory": case_dir.as_posix(),
                "opaque_alias": alias,
                "input_status": "included",
                "sources": included,
                "excluded_public_poc_sources": excluded_poc,
                "import_diagnostics": diagnostics,
            }
        )

    aliases = [c["opaque_alias"] for c in cases if c["opaque_alias"]]
    if len(aliases) != len(set(aliases)):
        raise BundleError("Random opaque sample alias collision")
    return cases, all_sources, payloads


def prepare(
    *, repository_root: Path, manifest_path: Path, destination: Path
) -> dict[str, Any]:
    """Create a new immutable-style bundle; refuse to overwrite any destination."""
    repository_root = repository_root.expanduser().absolute()
    manifest_path = manifest_path.expanduser().absolute()
    destination = destination.expanduser().absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Refusing to overwrite prepared bundle: {destination}")
    manifest_bytes, manifest = _read_manifest(manifest_path)
    cases, _, payloads = _collect_inputs(repository_root, manifest)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive directory creation avoids clobbering an existing prepared run.
    destination.mkdir()
    try:
        inputs_root = destination / "inputs"
        inputs_root.mkdir()
        for case in cases:
            alias = case["opaque_alias"]
            if alias is None:
                continue
            sample_root = inputs_root / alias
            source_root = sample_root / "src"
            source_root.mkdir(parents=True)
            for source in case["sources"]:
                relative = _safe_posix_path(
                    source["relative_path"], label="protocol relative source path"
                )
                target = source_root.joinpath(*relative.parts)
                if target.exists() or target.is_symlink():
                    raise BundleError(f"Duplicate staged input path: {target}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payloads[source["original_path"]])

        evaluation = destination / "evaluation"
        evaluation.mkdir()
        (evaluation / "dataset-manifest.snapshot.json").write_bytes(manifest_bytes)
        provenance = destination / "provenance"
        provenance.mkdir()
        host_map = {
            "schema_version": SCHEMA_VERSION,
            "dataset_manifest_sha256": _sha256(manifest_bytes),
            "selection": {
                "directory_prefix": "datasets/test_cases/",
                "expected_manifest_cases": EXPECTED_CASES,
                "included_source_rules": ["manifest-listed buggy sources"],
                "excluded_source_flags": ["public-reproduction"],
                "reconstructed_sources": "included and marked in this host-only map",
            },
            "detector_input_layout": "inputs/<opaque-alias>/src/<original buggy-relative path>",
            "cases": cases,
            "summary": _summary(cases, _sha256(manifest_bytes)),
        }
        (provenance / "source-map.json").write_text(
            json.dumps(host_map, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        validate(destination)
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise
    return host_map


def _summary(cases: list[dict[str, Any]], manifest_sha256: str) -> dict[str, Any]:
    included_cases = [c for c in cases if c["opaque_alias"]]
    included_sources = [s for c in cases for s in c["sources"]]
    excluded = [s for c in cases for s in c["excluded_public_poc_sources"]]
    imports = [i for c in cases for i in c["import_diagnostics"]]
    return {
        "manifest_sha256": manifest_sha256,
        "manifest_test_cases": len(cases),
        "included_case_count": len(included_cases),
        "omitted_case_count": len(cases) - len(included_cases),
        "included_source_count": len(included_sources),
        "excluded_public_poc_source_count": len(excluded),
        "included_reconstructed_source_count": sum(
            bool(s["reconstructed"]) for s in included_sources
        ),
        "unresolved_import_count_in_registered_sources": sum(
            not i["resolved_in_protocol_sources"] for i in imports
        ),
        "import_diagnostic_method": "text scan of source import directives; not a compiler result",
    }


def _walk_no_symlinks(directory: Path) -> tuple[set[str], set[str]]:
    files: set[str] = set()
    directories: set[str] = set()
    if directory.is_symlink() or not directory.is_dir():
        raise BundleError(f"Expected real directory: {directory}")
    for current, dirnames, filenames in os.walk(directory, followlinks=False):
        current_path = Path(current)
        for dirname in list(dirnames):
            entry = current_path / dirname
            if entry.is_symlink():
                raise BundleError(f"Symlink in prepared bundle: {entry}")
            directories.add(entry.relative_to(directory).as_posix())
        for filename in filenames:
            entry = current_path / filename
            if entry.is_symlink():
                raise BundleError(f"Symlink in prepared bundle: {entry}")
            if not entry.is_file():
                raise BundleError(f"Non-regular or symlink entry in bundle: {entry}")
            files.add(entry.relative_to(directory).as_posix())
    return files, directories


def validate(prepared: Path) -> dict[str, Any]:
    """Verify bundle paths, hashes, exact inventory, and host/input separation."""
    prepared = prepared.expanduser().absolute()
    if prepared.is_symlink() or not prepared.is_dir():
        raise BundleError(f"Prepared bundle is missing or is a symlink: {prepared}")
    expected_top = {"inputs", "evaluation", "provenance"}
    actual_top = {p.name for p in prepared.iterdir()}
    if actual_top != expected_top or any(p.is_symlink() for p in prepared.iterdir()):
        raise BundleError(f"Unexpected top-level bundle entries: {sorted(actual_top)}")
    snapshot = prepared / "evaluation" / "dataset-manifest.snapshot.json"
    source_map_path = prepared / "provenance" / "source-map.json"
    for p in (snapshot, source_map_path):
        if p.is_symlink() or not p.is_file():
            raise BundleError(f"Missing or symlinked required bundle file: {p}")
    if {p.name for p in (prepared / "evaluation").iterdir()} != {
        "dataset-manifest.snapshot.json"
    }:
        raise BundleError("Unexpected files in evaluation snapshot directory")
    if {p.name for p in (prepared / "provenance").iterdir()} != {"source-map.json"}:
        raise BundleError("Unexpected files in host-only provenance directory")
    snapshot_bytes = snapshot.read_bytes()
    mapping = json.loads(source_map_path.read_text(encoding="utf-8"))
    if mapping.get("schema_version") != SCHEMA_VERSION:
        raise BundleError("Unsupported host source-map schema")
    actual_manifest_hash = _sha256(snapshot_bytes)
    if mapping.get("dataset_manifest_sha256") != actual_manifest_hash:
        raise BundleError("Frozen dataset manifest hash mismatch")
    manifest = json.loads(snapshot_bytes)
    manifest_rows = _case_rows(manifest)
    if len(manifest_rows) != EXPECTED_CASES:
        raise BundleError("Frozen manifest no longer contains the expected test case set")

    records = mapping.get("cases")
    if not isinstance(records, list) or len(records) != EXPECTED_CASES:
        raise BundleError("Host source map must contain all manifest test cases")
    seen_case_ids: set[str] = set()
    seen_aliases: set[str] = set()
    expected_files: set[str] = set()
    expected_dirs: set[str] = set()
    all_input_sources: list[tuple[str, str]] = []
    manifest_by_id = {r["case_id"]: r for r in manifest_rows}
    map_case_ids: set[str] = set()
    for case in records:
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or case_id in seen_case_ids:
            raise BundleError("Duplicate or invalid case identity in host source map")
        seen_case_ids.add(case_id)
        map_case_ids.add(case_id)
        if case_id not in manifest_by_id:
            raise BundleError(f"Source map case is absent from frozen manifest: {case_id}")
        alias = case.get("opaque_alias")
        sources = case.get("sources")
        excluded = case.get("excluded_public_poc_sources")
        if not isinstance(sources, list) or not isinstance(excluded, list):
            raise BundleError(f"Invalid source lists in map for {case_id}")
        case_dir = _safe_posix_path(case.get("case_directory"), label="mapped case dir")
        if case_dir.as_posix() != manifest_by_id[case_id].get("directory"):
            raise BundleError(f"Mapped case directory mismatch: {case_id}")
        manifest_sources = manifest_by_id[case_id].get("source_files")
        if not isinstance(manifest_sources, list) or not manifest_sources:
            raise BundleError(f"Invalid source inventory in frozen manifest: {case_id}")
        expected_included_records: dict[str, dict[str, Any]] = {}
        expected_excluded_records: dict[str, dict[str, Any]] = {}
        for manifest_source in manifest_sources:
            original, relative = _source_relpath(manifest_by_id[case_id], manifest_source)
            target = (
                expected_excluded_records
                if _is_public_poc(manifest_source)
                else expected_included_records
            )
            if original in expected_included_records or original in expected_excluded_records:
                raise BundleError(f"Duplicate source path in frozen manifest: {original}")
            target[original] = {
                "relative_path": relative.as_posix(),
                "sha256": manifest_source.get("sha256"),
                "source_provenance": manifest_source.get("source_provenance"),
                "source_origin": manifest_source.get("source_origin"),
                "source_flags": manifest_source.get("source_flags") or [],
                "reconstructed": "reconstructed"
                in (manifest_source.get("source_flags") or [])
                or manifest_source.get("source_provenance") == "reconstructed",
            }
        mapped_included = {
            source.get("original_path"): source for source in sources
        }
        mapped_excluded = {
            source.get("original_path"): source for source in excluded
        }
        if set(mapped_included) != set(expected_included_records):
            raise BundleError(f"Included source inventory differs from manifest: {case_id}")
        if set(mapped_excluded) != set(expected_excluded_records):
            raise BundleError(f"Excluded PoC inventory differs from manifest: {case_id}")
        if alias is None:
            if expected_included_records or case.get("input_status") != "omitted_no_non_poc_sources":
                raise BundleError(f"Invalid omitted case record: {case_id}")
            continue
        if not isinstance(alias, str) or not OPAQUE_ALIAS_RE.fullmatch(alias):
            raise BundleError(f"Invalid opaque sample alias: {alias!r}")
        if alias in seen_aliases or case_id in alias:
            raise BundleError(f"Duplicate or identifying opaque alias: {alias}")
        seen_aliases.add(alias)
        if case.get("input_status") != "included":
            raise BundleError(f"Unexpected input status for included case: {case_id}")
        for source_path, expected_record in expected_included_records.items():
            mapped = mapped_included[source_path]
            if any(mapped.get(key) != value for key, value in expected_record.items()):
                raise BundleError(f"Included source metadata differs from manifest: {source_path}")
            if _is_public_poc(mapped):
                raise BundleError(f"Public-reproduction source reached detector input: {source_path}")
        for source_path, expected_record in expected_excluded_records.items():
            mapped = mapped_excluded[source_path]
            if any(mapped.get(key) != value for key, value in expected_record.items()):
                raise BundleError(f"Excluded PoC metadata differs from manifest: {source_path}")
        src_rel = PurePosixPath("inputs", alias, "src")
        expected_dirs.add(PurePosixPath("inputs", alias).as_posix())
        expected_dirs.add(src_rel.as_posix())
        seen_source_paths: set[str] = set()
        for source in sources:
            original = _safe_posix_path(source.get("original_path"), label="host source path")
            expected_prefix = PurePosixPath(*case_dir.parts, "buggy")
            if original.parts[: len(expected_prefix.parts)] != expected_prefix.parts:
                raise BundleError(f"Host source path escapes buggy source scope: {original}")
            relative = _safe_posix_path(source.get("relative_path"), label="relative input path")
            if relative.as_posix() != PurePosixPath(
                *original.parts[len(expected_prefix.parts) :]
            ).as_posix():
                raise BundleError(f"Mapped relative source path mismatch: {original}")
            if LABEL_WORD_RE.search(relative.as_posix()) or FINDING_ID_RE.search(
                relative.as_posix()
            ):
                raise BundleError(f"Input path exposes label/finding token: {relative}")
            if relative.as_posix() in seen_source_paths:
                raise BundleError(f"Duplicate source entry in case: {case_id}: {relative}")
            seen_source_paths.add(relative.as_posix())
            digest = source.get("sha256")
            if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
                raise BundleError(f"Invalid recorded source SHA-256: {case_id}")
            staged = PurePosixPath(*src_rel.parts, *relative.parts).as_posix()
            if staged in expected_files:
                raise BundleError(f"Duplicate staged source path: {staged}")
            expected_files.add(staged)
            parent = PurePosixPath(staged).parent
            while parent.as_posix() not in {".", "inputs"}:
                expected_dirs.add(parent.as_posix())
                parent = parent.parent
            all_input_sources.append((staged, digest))
        for source in excluded:
            if not isinstance(source, dict):
                raise BundleError(f"Invalid excluded PoC record in {case_id}")
            if "public-reproduction" not in (source.get("source_flags") or []) and source.get(
                "source_provenance"
            ) != "public-reproduction":
                raise BundleError(f"Non-PoC file listed as excluded PoC: {case_id}")

    if map_case_ids != set(manifest_by_id):
        raise BundleError("Host source map case set differs from the frozen manifest")
    inputs_root = prepared / "inputs"
    input_files, input_dirs = _walk_no_symlinks(inputs_root)
    expected_input_files = {p.removeprefix("inputs/") for p in expected_files}
    expected_input_dirs = {p.removeprefix("inputs/") for p in expected_dirs if p.startswith("inputs/")}
    if input_files != expected_input_files:
        extra = sorted(input_files - expected_input_files)
        missing = sorted(expected_input_files - input_files)
        raise BundleError(f"Input inventory mismatch; extra={extra[:5]}, missing={missing[:5]}")
    if input_dirs != expected_input_dirs:
        extra = sorted(input_dirs - expected_input_dirs)
        missing = sorted(expected_input_dirs - input_dirs)
        raise BundleError(f"Input directory mismatch; extra={extra[:5]}, missing={missing[:5]}")
    for relative, expected_hash in all_input_sources:
        path = prepared / PurePosixPath(relative)
        if _sha256(path.read_bytes()) != expected_hash:
            raise BundleError(f"Staged source SHA-256 mismatch: {relative}")
    return {
        "valid": True,
        "case_count": EXPECTED_CASES,
        "included_case_count": len(seen_aliases),
        "source_count": len(all_input_sources),
        "manifest_sha256": actual_manifest_hash,
        "unresolved_imports": mapping.get("summary", {}).get(
            "unresolved_import_count_in_registered_sources"
        ),
        "import_results_are_compile_claims": False,
    }


def _default_repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare", help="Create a new non-overwriting source bundle")
    prep.add_argument("--output", required=True, type=Path)
    prep.add_argument("--repo-root", type=Path, default=_default_repo_root())
    prep.add_argument("--manifest", type=Path)
    check = commands.add_parser("validate", help="Validate an existing source bundle")
    check.add_argument("--prepared", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            repo_root = args.repo_root.resolve()
            manifest = args.manifest or (repo_root / "datasets/manifest.json")
            bundle = prepare(
                repository_root=repo_root,
                manifest_path=manifest,
                destination=args.output,
            )
            print(json.dumps(bundle["summary"], ensure_ascii=False, sort_keys=True))
        else:
            print(json.dumps(validate(args.prepared), ensure_ascii=False, sort_keys=True))
    except (BundleError, FileExistsError, OSError, json.JSONDecodeError) as exc:
        print(f"input_bundle: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
