"""Build an evaluation-only view of the Solidity sources mounted for ACTaint.

Primary protocol sources remain unchanged. This adapter adds only Solidity
files that are reachable from a selected detector root's entrypoint through
imports in that root's hash-verified input tree. The resulting lineage is
host-only evidence; it must not be placed in detector prompts or GT scope.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
from typing import Any

TOOLS = Path(__file__).resolve().parent
EXPERIMENT = TOOLS.parent
REPOSITORY = EXPERIMENT.parents[1]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from build_dependency_contexts import imports  # noqa: E402
from audit_import_closure_v2 import resolve  # noqa: E402

ROOT_ID_RE = re.compile(r"root-[0-9a-f]{20}\Z")
SAMPLE_ID_RE = re.compile(r"sample-[0-9a-f]{20}\Z")
SHA_RE = re.compile(r"[0-9a-f]{64}\Z")


class SourceContextError(ValueError):
    """The selected detector source context cannot be verified safely."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SourceContextError(f"Cannot read source-context artifact: {path}") from exc


def _relative_file_ref(value: Any, repository_root: Path) -> tuple[Path, str]:
    if not isinstance(value, dict):
        raise SourceContextError("Artifact reference must be an object")
    name, expected = value.get("path"), value.get("sha256")
    if not isinstance(name, str) or not name or not isinstance(expected, str) or not SHA_RE.fullmatch(expected):
        raise SourceContextError("Artifact reference needs a path and SHA-256")
    path = Path(name)
    if not path.is_absolute():
        path = repository_root / path
    try:
        if path.is_symlink():
            raise SourceContextError("Artifact paths may not be symlinks")
        resolved = path.resolve(strict=True)
        relative = resolved.relative_to(repository_root.resolve()).as_posix()
    except SourceContextError:
        raise
    except (OSError, ValueError) as exc:
        raise SourceContextError("Artifact path must resolve inside the repository") from exc
    if not resolved.is_file() or resolved.is_symlink():
        raise SourceContextError("Artifact reference must name a regular, non-symlink file")
    actual = sha256_bytes(resolved.read_bytes())
    if actual != expected:
        raise SourceContextError(f"Artifact SHA-256 mismatch: {relative}")
    return resolved, relative


def _source_rows(rows: Any, label: str) -> list[dict[str, str]]:
    if not isinstance(rows, list):
        raise SourceContextError(f"{label} must be a list")
    out: list[dict[str, str]] = []
    paths: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise SourceContextError(f"{label} entries must be objects")
        name, text, expected = row.get("path"), row.get("text"), row.get("sha256")
        if not isinstance(name, str) or not isinstance(text, str) or not isinstance(expected, str):
            raise SourceContextError(f"Invalid {label} source fields")
        posix = PurePosixPath(name)
        if (name != posix.as_posix() or posix.is_absolute() or ".." in posix.parts
                or "\\" in name or posix.suffix != ".sol" or name in paths):
            raise SourceContextError(f"Invalid or duplicate {label} source path: {name}")
        actual = sha256_bytes(text.encode("utf-8"))
        if expected != actual:
            raise SourceContextError(f"Source text/hash mismatch: {name}")
        paths.add(name)
        out.append({"path": name, "sha256": actual, "text": text})
    return out


def _tree_sha256(directory: Path) -> str:
    """Match batch_runner_v2.tree_sha256 over every file and relative path."""
    if directory.is_symlink() or not directory.is_dir():
        raise SourceContextError("Selected ACTaint input must be a real directory")
    files: list[Path] = []
    for current, dirs, names in os.walk(directory, followlinks=False):
        base = Path(current)
        if any((base / name).is_symlink() for name in dirs + names):
            raise SourceContextError("Symlinks are forbidden in the selected ACTaint input")
        files.extend(base / name for name in names)
    digest = hashlib.sha256()
    for path in sorted(files, key=lambda p: p.relative_to(directory).as_posix()):
        if not path.is_file():
            raise SourceContextError("ACTaint input may contain only regular files")
        relative = path.relative_to(directory).as_posix().encode("utf-8")
        payload = path.read_bytes()
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(len(payload).to_bytes(8, "big"))
        digest.update(payload)
    return digest.hexdigest()


def _artifact_inventory(source_evidence_index: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = source_evidence_index.get("files", [])
    if not isinstance(rows, list):
        raise SourceContextError("source_evidence_index.files must be a list")
    inventory: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("path"), str):
            raise SourceContextError("Invalid source evidence artifact row")
        name = row["path"]
        if name in inventory:
            raise SourceContextError(f"Duplicate artifact inventory path: {name}")
        inventory[name] = row
    return inventory


def _record_artifact(artifacts: dict[str, dict[str, Any]], path: str, payload: bytes) -> dict[str, Any]:
    row = {"path": path, "sha256": sha256_bytes(payload), "bytes": len(payload)}
    previous = artifacts.get(path)
    if previous is not None and previous != row:
        raise SourceContextError(f"Conflicting artifact bytes for {path}")
    artifacts[path] = row
    return row


def _selected_root_rows(index: dict[str, Any]) -> list[dict[str, Any]]:
    roots = index.get("roots")
    if not isinstance(roots, list):
        raise SourceContextError("source_evidence_index.roots must be a list")
    seen: set[str] = set()
    selected: list[dict[str, Any]] = []
    for row in roots:
        if not isinstance(row, dict):
            raise SourceContextError("Root evidence rows must be objects")
        root_id = row.get("root_id")
        if not isinstance(root_id, str) or not ROOT_ID_RE.fullmatch(root_id) or root_id in seen:
            raise SourceContextError("Root IDs must be unique neutral root identifiers")
        seen.add(root_id)
        attempt = row.get("selected_attempt")
        status = row.get("status_class") or row.get("final_status_class")
        lineage = row.get("artifact_lineage")
        if attempt is None and ("first_attempt" in row or "retry_attempt" in row):
            # Accept the operational merge directly: the retry replaces only
            # a failed first attempt; otherwise first-attempt lineage stands.
            retry = row.get("retry_attempt")
            first = row.get("first_attempt")
            if not isinstance(first, dict):
                raise SourceContextError("Merged root is missing first_attempt")
            attempt = "retry_attempt" if retry is not None and first.get("status_class") == "failure" else "first_attempt"
            chosen = row.get(attempt)
            lineage = chosen.get("artifact_lineage") if isinstance(chosen, dict) else None
            status = row.get("final_status_class") or (chosen.get("status_class") if isinstance(chosen, dict) else None)
        if attempt not in {"first_attempt", "retry_attempt"}:
            raise SourceContextError(f"Missing selected_attempt for {root_id}")
        if status not in {"success", "no_candidates"}:
            raise SourceContextError(f"Selected root is incomplete: {root_id} ({status})")
        if not isinstance(lineage, dict):
            raise SourceContextError(f"Missing selected artifact lineage for {root_id}")
        selected.append({"root_id": root_id, "sample_id": row.get("sample_id"),
                         "selected_attempt": attempt, "status_class": status,
                         "artifact_lineage": lineage})
    return selected


def _checked_run(root: dict[str, Any], artifact_inventory: dict[str, dict[str, Any]],
                 repository_root: Path) -> tuple[dict[str, Any], Path, str, dict[str, Any]]:
    root_id, status = root["root_id"], root["status_class"]
    kind = "detect_run" if status == "success" else "preflight_run"
    reference = root["artifact_lineage"].get(kind)
    if not isinstance(reference, dict) or reference.get("exists") is False:
        raise SourceContextError(f"Missing selected {kind} for {root_id}")
    run_path, relative = _relative_file_ref(reference, repository_root)
    inventory_row = artifact_inventory.get(relative)
    if artifact_inventory and (inventory_row is None or inventory_row.get("sha256") != reference["sha256"]
                                or inventory_row.get("bytes") != reference.get("bytes")):
        raise SourceContextError(f"Selected run is not bound by source evidence index: {relative}")
    run = _read_json(run_path)
    if run.get("root_id") != root_id or run.get("sample_id") != root.get("sample_id"):
        raise SourceContextError(f"Selected run identity mismatch for {root_id}")
    expected_mode = "detect" if status == "success" else "preflight"
    if run.get("mode") != expected_mode:
        raise SourceContextError(f"Selected run mode mismatch for {root_id}")
    input_dir = run_path.parent / "input"
    tree_hash = run.get("source_tree_sha256")
    if not isinstance(tree_hash, str) or _tree_sha256(input_dir) != tree_hash:
        raise SourceContextError(f"Selected source tree hash mismatch for {root_id}")
    entrypoint = run.get("entrypoint")
    posix = PurePosixPath(entrypoint) if isinstance(entrypoint, str) else PurePosixPath(".")
    if (not isinstance(entrypoint, str) or entrypoint != posix.as_posix() or posix.is_absolute()
            or ".." in posix.parts or "\\" in entrypoint or posix.suffix != ".sol"):
        raise SourceContextError(f"Invalid selected entrypoint for {root_id}")
    entry_path = input_dir.joinpath(*posix.parts)
    if not entry_path.is_file() or entry_path.is_symlink():
        raise SourceContextError(f"Selected entrypoint is absent from mounted input: {root_id}")
    entry_hash = sha256_bytes(entry_path.read_bytes())
    if entry_hash != run.get("entrypoint_sha256"):
        raise SourceContextError(f"Selected entrypoint SHA-256 mismatch for {root_id}")
    return run, input_dir, relative, reference


def expand_sources(case_bundle: dict[str, Any], source_map_case: dict[str, Any],
                   source_evidence_index: dict[str, Any], *,
                   repository_root: Path = REPOSITORY) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Return primary sources plus verified mounted import-closure context.

    `source_evidence_index.roots` accepts either selected compatibility rows
    (root-level `selected_attempt`) or the merged operational summary rows
    (`first_attempt`/`retry_attempt`). Only roots for this case's opaque sample
    are inspected. Failed/incomplete selected roots are rejected, never treated
    as empty evidence. The returned lineage is host-only and must be sealed
    outside the Judge's prepared input.
    """
    repository_root = repository_root.resolve(strict=True)
    case_id = case_bundle.get("case_id")
    if not isinstance(case_id, str) or source_map_case.get("case_id") != case_id:
        raise SourceContextError("Case bundle and source-map row identity differ")
    sample_id = source_map_case.get("opaque_alias")
    if not isinstance(sample_id, str) or not SAMPLE_ID_RE.fullmatch(sample_id):
        raise SourceContextError("Source-map row has no neutral sample alias")
    primary = _source_rows(case_bundle.get("sources"), "primary sources")
    primary_pairs = {(row["path"], row["sha256"]) for row in primary}
    roots = [row for row in _selected_root_rows(source_evidence_index) if row["sample_id"] == sample_id]
    if not roots:
        raise SourceContextError(f"No selected detector root for case alias {sample_id}")
    inventory = _artifact_inventory(source_evidence_index)
    expanded = list(primary)
    added: dict[str, dict[str, str]] = {}
    root_lineage: list[dict[str, Any]] = []
    artifacts: dict[str, dict[str, Any]] = {}

    parser_paths = (TOOLS / "build_dependency_contexts.py", TOOLS / "audit_import_closure_v2.py")
    parser_artifacts = []
    for parser_path in parser_paths:
        rel = parser_path.resolve().relative_to(REPOSITORY).as_posix()
        raw = parser_path.read_bytes()
        parser_artifacts.append(_record_artifact(artifacts, rel, raw))

    for root in roots:
        run, input_dir, run_relative, run_ref = _checked_run(root, inventory, repository_root)
        run_path = repository_root / run_relative
        _record_artifact(artifacts, run_relative, run_path.read_bytes())
        mounted_tree_files: list[dict[str, Any]] = []
        for mounted in sorted((p for p in input_dir.rglob("*") if p.is_file()),
                              key=lambda p: p.relative_to(input_dir).as_posix()):
            original_path = mounted.relative_to(input_dir).as_posix()
            artifact_path = mounted.resolve().relative_to(repository_root).as_posix()
            raw = mounted.read_bytes()
            indexed = inventory.get(artifact_path)
            if inventory and (indexed is None or indexed.get("sha256") != sha256_bytes(raw)
                              or indexed.get("bytes") != len(raw)):
                raise SourceContextError(f"Mounted source is not bound by source evidence index: {artifact_path}")
            _record_artifact(artifacts, artifact_path, raw)
            mounted_tree_files.append({"original_relative_path": original_path,
                                       "artifact_path": artifact_path,
                                       "sha256": sha256_bytes(raw), "bytes": len(raw)})
        files: dict[str, Path] = {}
        for path in input_dir.rglob("*.sol"):
            if path.is_symlink() or not path.is_file():
                raise SourceContextError(f"Invalid Solidity file in selected source tree: {path}")
            relative = path.relative_to(input_dir).as_posix()
            posix = PurePosixPath(relative)
            if posix.is_absolute() or ".." in posix.parts or "\\" in relative:
                raise SourceContextError(f"Invalid Solidity path in selected source tree: {relative}")
            files[relative] = path

        remappings = run.get("remappings", [])
        if not isinstance(remappings, list) or any(not isinstance(item, str) for item in remappings):
            raise SourceContextError(f"Invalid compiler remappings for {root['root_id']}")
        queue = [run["entrypoint"]]
        reached: set[str] = set()
        unresolved: list[dict[str, str]] = []
        while queue:
            importer = queue.pop(0)
            if importer in reached:
                continue
            reached.add(importer)
            importer_path = files.get(importer)
            if importer_path is None:
                unresolved.append({"importer": importer, "specifier": "<entrypoint>",
                                   "resolved_path": importer, "reason": "not_mounted"})
                continue
            text = importer_path.read_text(encoding="utf-8")
            for specifier in imports(text):
                resolved = resolve(specifier, importer, remappings)
                safe = PurePosixPath(resolved)
                if (safe.is_absolute() or ".." in safe.parts or "\\" in resolved
                        or safe.as_posix() != resolved):
                    unresolved.append({"importer": importer, "specifier": specifier,
                                       "resolved_path": resolved, "reason": "outside_source_tree"})
                    continue
                if resolved not in files:
                    unresolved.append({"importer": importer, "specifier": specifier,
                                       "resolved_path": resolved, "reason": "not_mounted"})
                    continue
                if resolved not in reached:
                    queue.append(resolved)

        added_for_root: list[str] = []
        files_for_root: list[dict[str, Any]] = []
        for relative in sorted(reached):
            path = files.get(relative)
            if path is None:
                continue
            raw = path.read_bytes()
            text = raw.decode("utf-8")
            digest = sha256_bytes(raw)
            primary_match = next((p for p in primary if p["path"] == relative and p["sha256"] == digest), None)
            screen_path = primary_match["path"] if primary_match else f"contexts/{root['root_id']}/{relative}"
            if primary_match is None:
                row = {"path": screen_path, "sha256": digest, "text": text}
                prior = added.get(screen_path)
                if prior is not None and prior != row:
                    raise SourceContextError(f"Conflicting mounted source alias: {screen_path}")
                if prior is None:
                    added[screen_path] = row
                    expanded.append(row)
                    added_for_root.append(screen_path)
            files_for_root.append({"source_path": screen_path, "original_relative_path": relative,
                                   "sha256": digest, "bytes": len(raw),
                                   "role": "primary_protocol_source" if primary_match else
                                   ("mounted_entrypoint" if relative == run["entrypoint"]
                                    else "mounted_import_closure")})

        root_lineage.append({
            "root_id": root["root_id"], "sample_id": sample_id,
            "selected_attempt": root["selected_attempt"], "status_class": root["status_class"],
            "run_artifact": {"path": run_relative, "sha256": run_ref["sha256"],
                             "bytes": run_path.stat().st_size},
            "source_tree_sha256": run["source_tree_sha256"],
            "entrypoint": run["entrypoint"], "entrypoint_sha256": run["entrypoint_sha256"],
            "compiler_version": run.get("compiler_version"), "remappings": remappings,
            "mounted_tree_files": mounted_tree_files,
            "reachable_source_count": len(reached), "reachable_sources": files_for_root,
            "added_context_paths": added_for_root,
            "unresolved_imports": unresolved,
        })

    lineage = {
        "schema_version": 1,
        "scope": "Mounted ACTaint input import-closure, supplied only as post-detection supporting context; not a claim that ACTaint's LLM prompt contained these dependency files.",
        "case_id": case_id,
        "primary_sources_unchanged": [{"path": row["path"], "sha256": row["sha256"]}
                                       for row in primary],
        "selected_roots": root_lineage,
        "added_context_sources": [{"path": row["path"], "sha256": row["sha256"]}
                                   for row in expanded[len(primary):]],
        "artifacts": sorted(artifacts.values(), key=lambda row: row["path"]),
        "parser_artifacts": parser_artifacts,
        "parser": "build_dependency_contexts.imports + audit_import_closure_v2.resolve; unresolved imports remain host-only lineage and are not fetched.",
    }
    return expanded, lineage


def verify_source_contexts(primary_sources: list[dict[str, Any]],
                           expanded_sources: list[dict[str, Any]],
                           lineage: dict[str, Any], artifact_loader) -> None:
    """Portable, offline verification using a caller-supplied artifact loader.

    `artifact_loader(path)` must return the exact frozen bytes for a repository-
    relative artifact path. The verifier reconstructs each mounted source tree,
    checks its hash, recomputes import closure using the frozen parser modules,
    and proves that expanded_sources contains exactly the primary rows plus the
    closure aliases recorded in lineage. It never consults the live dataset.
    """
    primary = _source_rows(primary_sources, "primary sources")
    expanded = _source_rows(expanded_sources, "expanded sources")
    if lineage.get("schema_version") != 1:
        raise SourceContextError("Unsupported source-context lineage version")
    primary_identity = [{"path": row["path"], "sha256": row["sha256"]} for row in primary]
    if lineage.get("primary_sources_unchanged") != primary_identity:
        raise SourceContextError("Primary protocol source identity changed")

    expected_rows = list(primary)
    expected_by_path = {row["path"]: row for row in primary}
    expected_artifacts: dict[str, dict[str, Any]] = {}
    root_rows = lineage.get("selected_roots")
    if not isinstance(root_rows, list) or not root_rows:
        raise SourceContextError("Lineage has no selected roots")

    def load_ref(path: str, expected_sha: str, expected_bytes: int | None = None) -> bytes:
        if not isinstance(path, str) or not path:
            raise SourceContextError("Invalid portable artifact path")
        try:
            payload = artifact_loader(path)
        except Exception as exc:
            raise SourceContextError(f"Cannot load frozen artifact: {path}") from exc
        if not isinstance(payload, bytes):
            raise SourceContextError(f"Artifact loader must return bytes: {path}")
        if sha256_bytes(payload) != expected_sha or (expected_bytes is not None and len(payload) != expected_bytes):
            raise SourceContextError(f"Portable artifact hash/size mismatch: {path}")
        _record_artifact(expected_artifacts, path, payload)
        return payload

    for root in root_rows:
        if not isinstance(root, dict) or not ROOT_ID_RE.fullmatch(str(root.get("root_id", ""))):
            raise SourceContextError("Invalid selected root lineage")
        if root.get("status_class") not in {"success", "no_candidates"}:
            raise SourceContextError("Incomplete roots cannot be source-context verified")
        run_ref = root.get("run_artifact")
        if not isinstance(run_ref, dict):
            raise SourceContextError("Missing portable run artifact reference")
        run_bytes = load_ref(run_ref.get("path"), run_ref.get("sha256"), run_ref.get("bytes"))
        try:
            run = json.loads(run_bytes.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise SourceContextError("Portable run manifest is invalid JSON") from exc
        if (run.get("root_id") != root["root_id"] or run.get("sample_id") != root.get("sample_id")
                or run.get("mode") != ("detect" if root["status_class"] == "success" else "preflight")):
            raise SourceContextError("Portable run identity/status does not match lineage")

        mounted = root.get("mounted_tree_files")
        if not isinstance(mounted, list) or not mounted:
            raise SourceContextError("Lineage must enumerate every mounted tree file")
        mounted_text: dict[str, str] = {}
        tree_digest = hashlib.sha256()
        mounted_by_path: dict[str, bytes] = {}
        for item in mounted:
            if not isinstance(item, dict):
                raise SourceContextError("Mounted tree inventory rows must be objects")
            relative = item.get("original_relative_path")
            artifact_path = item.get("artifact_path")
            relpath = PurePosixPath(relative) if isinstance(relative, str) else PurePosixPath(".")
            if (not isinstance(relative, str) or relative != relpath.as_posix() or relpath.is_absolute()
                    or ".." in relpath.parts or "\\" in relative):
                raise SourceContextError("Invalid mounted tree relative path")
            payload = load_ref(artifact_path, item.get("sha256"), item.get("bytes"))
            if relative in mounted_by_path:
                raise SourceContextError("Duplicate mounted tree relative path")
            mounted_by_path[relative] = payload
            if relative.endswith(".sol"):
                mounted_text[relative] = payload.decode("utf-8")
        if set(mounted_by_path) != {item["original_relative_path"] for item in mounted}:
            raise SourceContextError("Mounted input inventory is inconsistent")
        for relative, payload in sorted(mounted_by_path.items()):
            name = relative.encode("utf-8")
            tree_digest.update(len(name).to_bytes(8, "big"))
            tree_digest.update(name)
            tree_digest.update(len(payload).to_bytes(8, "big"))
            tree_digest.update(payload)
        if tree_digest.hexdigest() != root.get("source_tree_sha256") or run.get("source_tree_sha256") != root.get("source_tree_sha256"):
            raise SourceContextError("Portable mounted source tree hash mismatch")

        entrypoint = root.get("entrypoint")
        if (entrypoint != run.get("entrypoint") or entrypoint not in mounted_text
                or sha256_bytes(mounted_by_path[entrypoint]) != root.get("entrypoint_sha256")
                or run.get("entrypoint_sha256") != root.get("entrypoint_sha256")):
            raise SourceContextError("Portable entrypoint binding mismatch")
        remappings = root.get("remappings")
        if remappings != run.get("remappings", []):
            raise SourceContextError("Portable import remappings changed")

        reached: set[str] = set()
        unresolved: list[dict[str, str]] = []
        queue = [entrypoint]
        while queue:
            importer = queue.pop(0)
            if importer in reached:
                continue
            reached.add(importer)
            source = mounted_text.get(importer)
            if source is None:
                unresolved.append({"importer": importer, "specifier": "<entrypoint>",
                                   "resolved_path": importer, "reason": "not_mounted"})
                continue
            for specifier in imports(source):
                resolved = resolve(specifier, importer, remappings)
                safe = PurePosixPath(resolved)
                if (safe.is_absolute() or ".." in safe.parts or "\\" in resolved
                        or safe.as_posix() != resolved):
                    unresolved.append({"importer": importer, "specifier": specifier,
                                       "resolved_path": resolved, "reason": "outside_source_tree"})
                elif resolved not in mounted_text:
                    unresolved.append({"importer": importer, "specifier": specifier,
                                       "resolved_path": resolved, "reason": "not_mounted"})
                elif resolved not in reached:
                    queue.append(resolved)

        expected_reachable = []
        added_context_paths = []
        for relative in sorted(reached):
            if relative not in mounted_text:
                continue
            payload = mounted_by_path[relative]
            digest = sha256_bytes(payload)
            primary_match = next((row for row in primary
                                  if row["path"] == relative and row["sha256"] == digest), None)
            screen_path = primary_match["path"] if primary_match else f"contexts/{root['root_id']}/{relative}"
            expected_reachable.append({"source_path": screen_path, "original_relative_path": relative,
                                       "sha256": digest, "bytes": len(payload),
                                       "role": "primary_protocol_source" if primary_match else
                                       ("mounted_entrypoint" if relative == entrypoint
                                        else "mounted_import_closure")})
            if primary_match is None:
                row = {"path": screen_path, "sha256": digest, "text": payload.decode("utf-8")}
                prior = expected_by_path.get(screen_path)
                if prior is not None and prior != row:
                    raise SourceContextError(f"Portable context path collision: {screen_path}")
                if prior is None:
                    expected_by_path[screen_path] = row
                    expected_rows.append(row)
                added_context_paths.append(screen_path)

        if (root.get("reachable_source_count") != len(reached)
                or root.get("reachable_sources") != expected_reachable
                or root.get("added_context_paths") != added_context_paths
                or root.get("unresolved_imports") != unresolved):
            raise SourceContextError(f"Portable import-closure lineage mismatch: {root['root_id']}")

    expected_added = [{"path": row["path"], "sha256": row["sha256"]}
                      for row in expected_rows[len(primary):]]
    if lineage.get("added_context_sources") != expected_added:
        raise SourceContextError("Portable added-source inventory differs from lineage")
    if expanded != expected_rows:
        raise SourceContextError("Expanded sources are not exactly primary plus verified import closures")
    for parser_ref in lineage.get("parser_artifacts", []):
        if not isinstance(parser_ref, dict):
            raise SourceContextError("Parser artifact references must be objects")
        load_ref(parser_ref.get("path"), parser_ref.get("sha256"), parser_ref.get("bytes"))
    if lineage.get("artifacts") != sorted(expected_artifacts.values(), key=lambda row: row["path"]):
        raise SourceContextError("Portable artifact inventory differs from lineage")


