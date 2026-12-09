"""Build v9-compatible case bundles from the sealed ACTaint batch reports.

``assemble_cases`` returns a host wrapper with ``case_bundles`` and a separate
``source_evidence_index``. Only the former is eligible for Judge preparation;
its report block text is copied byte-for-byte from saved Taint responses (or
rendered by the frozen tx.origin rule). The evidence index is host-only and
contains case/root identities, original paths, complete selected-call hashes,
and the exact compiled source trees needed to rebuild each bundle.
"""
from __future__ import annotations

from collections import defaultdict
import copy
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ROOT_ID_RE = re.compile(r"^root-[0-9a-f]{20}$")
SAMPLE_ID_RE = re.compile(r"^sample-[0-9a-f]{20}$")
ALLOWED_ORIGINAL_ISSUE = "upstream_sink_parser_returned_empty"


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_json_sha256(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return _sha_bytes(encoded)


def _sha_path(path: Path) -> str:
    return _sha_bytes(path.read_bytes())


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _canonical_relative(value: Any, label: str) -> PurePosixPath:
    _require(isinstance(value, str) and value and "\\" not in value,
             f"{label} must be a nonempty POSIX relative path")
    path = PurePosixPath(value)
    _require(not path.is_absolute() and ".." not in path.parts and "." not in path.parts
             and path.as_posix() == value and bool(path.parts), f"Invalid {label}: {value}")
    return path


def _resolve_repo_path(value: Any, label: str) -> Path:
    rel = _canonical_relative(value, label)
    path = ROOT / rel.as_posix()
    if path.is_symlink():
        raise ValueError(f"{label} cannot be a symlink: {value}")
    resolved = path.resolve(strict=True)
    resolved.relative_to(ROOT.resolve())
    return resolved


def _resolve_effective(index_path: Path, record: dict) -> Path:
    rel = _canonical_relative(record.get("path"), "effective result path")
    if record.get("kind") == "derived_compatibility_result":
        candidate = index_path.parent / rel.as_posix()
        candidate = candidate.resolve(strict=True)
        candidate.relative_to(index_path.parent.resolve())
    else:
        candidate = _resolve_repo_path(rel.as_posix(), "effective result path")
    if candidate.is_symlink() or not candidate.is_file():
        raise ValueError("Effective result is missing or unsafe")
    if _sha_path(candidate) != record.get("sha256") or candidate.stat().st_size != record.get("bytes"):
        raise ValueError("Effective result hash/size mismatch")
    return candidate


def _tree_sha256(source_dir: Path) -> str:
    if source_dir.is_symlink() or not source_dir.is_dir():
        raise ValueError("Compiled source_dir must be a real directory")
    digest = hashlib.sha256()
    files: list[Path] = []
    for current, dirs, names in __import__("os").walk(source_dir, followlinks=False):
        base = Path(current)
        if any((base / name).is_symlink() for name in dirs + names):
            raise ValueError("Symlinks are forbidden in compiled source_dir")
        files.extend(base / name for name in names)
    for path in sorted(files, key=lambda p: p.relative_to(source_dir).as_posix()):
        if not path.is_file():
            raise ValueError("Compiled source_dir may contain regular files only")
        relative = path.relative_to(source_dir).as_posix().encode("utf-8")
        content = path.read_bytes()
        digest.update(len(relative).to_bytes(8, "big")); digest.update(relative)
        digest.update(len(content).to_bytes(8, "big")); digest.update(content)
    return digest.hexdigest()


def _read_tree(source_dir: Path, root_id: str) -> list[dict]:
    rows = []
    for path in sorted(source_dir.rglob("*"), key=lambda p: p.relative_to(source_dir).as_posix()):
        if path.is_dir():
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError("Compiled source tree contains an unsafe file")
        relative = path.relative_to(source_dir).as_posix()
        _canonical_relative(relative, "compiled source path")
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        rows.append({"path": relative, "sha256": _sha_bytes(raw), "bytes": len(raw), "text": text,
                     "bundle_path": f"contexts/{root_id}/{relative}"})
    if not rows:
        raise ValueError("Compiled source tree is empty")
    return rows


def _verify_plan(plan_path: Path, source_map_path: Path) -> tuple[dict, dict, dict[str, dict], dict[str, dict]]:
    plan = _json(plan_path)
    _require(plan.get("schema_version") == 1, "Plan schema_version must be 1")
    bundle_root_value = plan.get("bundle_root")
    if bundle_root_value == ".":
        bundle_root = plan_path.parent.resolve(strict=True)
    else:
        bundle_root_name = _canonical_relative(bundle_root_value, "bundle_root")
        bundle_root = (plan_path.parent / bundle_root_name.as_posix()).resolve(strict=True)
    bundle_root.relative_to(ROOT.resolve())
    declared_map = _canonical_relative(plan.get("source_map"), "plan source_map")
    declared_map_path = (bundle_root / declared_map.as_posix()).resolve(strict=True)
    declared_map_path.relative_to(bundle_root)
    _require(declared_map_path == source_map_path.resolve(strict=True),
             "Provided source_map differs from the frozen plan mapping")
    source_map = _json(source_map_path)
    _require(source_map.get("schema_version") == 1
             and isinstance(source_map.get("selection"), dict)
             and source_map["selection"].get("directory_prefix") == "datasets/test_cases/",
             "Unsupported or non-test_cases source map")
    cases = source_map.get("cases")
    _require(isinstance(cases, list) and cases, "Source map must contain included cases")
    case_by_alias: dict[str, dict] = {}
    case_by_id: dict[str, dict] = {}
    for case in cases:
        _require(isinstance(case, dict) and case.get("input_status") == "included",
                 "Source map includes a non-included case")
        case_id, alias = case.get("case_id"), case.get("opaque_alias")
        _require(isinstance(case_id, str) and case_id and SAMPLE_ID_RE.fullmatch(alias or ""),
                 "Invalid case ID/opaque alias in source map")
        _require(alias not in case_by_alias and case_id not in case_by_id,
                 "Duplicate case ID or opaque source alias")
        sources = case.get("sources")
        _require(isinstance(sources, list) and sources, f"Included case {case_id} has no sources")
        seen_sources = set()
        for source in sources:
            _require(isinstance(source, dict), "Source map source record must be an object")
            relative = _canonical_relative(source.get("relative_path"), "source map relative_path").as_posix()
            digest = source.get("sha256")
            _require(SHA256_RE.fullmatch(digest or "") and relative not in seen_sources,
                     "Invalid or duplicate protocol source mapping")
            seen_sources.add(relative)
        case_by_alias[alias] = case
        case_by_id[case_id] = case

    entries = plan.get("entries")
    _require(isinstance(entries, list) and entries, "Plan must contain entries")
    plan_by_root: dict[str, dict] = {}
    for entry in entries:
        _require(isinstance(entry, dict), "Plan entry must be an object")
        root_id, sample_id = entry.get("root_id"), entry.get("sample_id")
        _require(ROOT_ID_RE.fullmatch(root_id or "") and SAMPLE_ID_RE.fullmatch(sample_id or ""),
                 "Invalid opaque root/sample identity")
        _require(root_id not in plan_by_root, "Duplicate root_id in frozen plan")
        source_map_case = case_by_alias.get(sample_id)
        _require(source_map_case is not None, "Plan sample_id has no source-map case")
        entrypoint = _canonical_relative(entry.get("entrypoint"), "plan entrypoint").as_posix()
        digest = entry.get("entrypoint_sha256")
        _require(SHA256_RE.fullmatch(digest or ""), "Invalid entrypoint SHA-256")
        matched = [source for source in source_map_case["sources"]
                   if source.get("relative_path") == entrypoint and source.get("sha256") == digest]
        if not matched:
            matched = [source for source in source_map_case["sources"] if source.get("sha256") == digest]
        _require(len(matched) == 1, "Plan entrypoint does not map uniquely by path/hash to a registered protocol source")
        source_dir_rel = _canonical_relative(entry.get("source_dir"), "plan source_dir")
        source_dir = (bundle_root / source_dir_rel.as_posix()).resolve(strict=True)
        source_dir.relative_to(bundle_root)
        _require(_tree_sha256(source_dir) == entry.get("source_tree_sha256"),
                 f"Compiled source tree hash mismatch for {root_id}")
        entrypoint_path = source_dir / entrypoint
        if entrypoint_path.is_symlink() or not entrypoint_path.is_file() or _sha_path(entrypoint_path) != digest:
            raise ValueError(f"Compiled entrypoint mismatch for {root_id}")
        plan_by_root[root_id] = {**entry, "_source_map_case": source_map_case,
                                "_source_dir": source_dir, "_source_record": matched[0]}

    # A complete detector-input manifest must account for every listed protocol source.
    mapped_pairs = {(entry["sample_id"], entry["_source_record"]["relative_path"], entry["entrypoint_sha256"])
                    for entry in plan_by_root.values()}
    expected_pairs = {(case["opaque_alias"], source["relative_path"], source["sha256"])
                      for case in cases for source in case["sources"]}
    _require(mapped_pairs == expected_pairs, "Frozen plan omits or adds registered protocol source roots")
    return plan, source_map, case_by_alias, plan_by_root


def _verify_compatibility_index(index_path: Path, index: dict) -> dict:
    _require(index.get("schema_version") == 1 and isinstance(index.get("roots"), list),
             "Unsupported compatibility index")
    manifest_path = index_path.parent / "compatibility-manifest.json"
    manifest = _json(manifest_path)
    _require(manifest.get("schema_version") == 1, "Unsupported compatibility manifest")
    files = manifest.get("files_sha256", {})
    _require(files.get("index.json") == _sha_path(index_path), "Compatibility index seal mismatch")
    _require(manifest.get("root_count") == len(index["roots"]), "Compatibility root count mismatch")
    for name, digest in files.items():
        _canonical_relative(name, "compatibility sealed file")
        path = (index_path.parent / name).resolve(strict=True)
        path.relative_to(index_path.parent.resolve())
        _require(_sha_path(path) == digest, "Compatibility file seal mismatch: " + name)
    return manifest


def _verified_record_file(record: dict, expected_kind: str, label: str) -> Path:
    _require(isinstance(record, dict) and record.get("exists", True) is True,
             f"Missing {label} artifact")
    _require(record.get("kind", expected_kind) == expected_kind, f"Unexpected {label} kind")
    path = _resolve_repo_path(record.get("path"), label)
    _require(path.is_file() and _sha_path(path) == record.get("sha256")
             and path.stat().st_size == record.get("bytes"), f"{label} hash/size mismatch")
    return path


def _verify_original_effective(index_path: Path, root: dict, result: dict,
                               compatibility_manifest: dict) -> tuple[Path, Path | None]:
    effective_record = root.get("effective_result")
    _require(isinstance(effective_record, dict), "Root lacks effective result record")
    effective_path = _resolve_effective(index_path, effective_record)
    original_record = root.get("original_result")
    original_path = None
    if isinstance(original_record, dict):
        _require(original_record.get("kind") == "detector_result", "Unexpected original result kind")
        original_path = _verified_record_file(original_record, "detector_result", "original detector result")
    elif effective_record.get("kind") != "no_candidates_evidence":
        raise ValueError("Completed detector root is missing original_result lineage")
    if effective_record.get("kind") == "no_candidates_evidence":
        _require(original_path is None, "No-candidate evidence must not masquerade as a detector result")
        _require(result.get("mode") == "preflight" and result.get("issues") == [],
                 "Invalid no-candidate evidence")
        return effective_path, None
    if effective_record.get("kind") == "derived_compatibility_result":
        _require(original_path is not None, "Derived result requires original result")
        rel = _canonical_relative(effective_record["path"], "derived result path").as_posix()
        compat_hash = compatibility_manifest.get("files_sha256", {}).get(rel)
        _require(compat_hash == effective_record["sha256"], "Derived result is not sealed by compatibility manifest")
        original = _json(original_path)
        allowed = root["original_result"].get("issues")
        _require(isinstance(allowed, list) and len(allowed) == 1
                 and allowed[0].get("issue") == ALLOWED_ORIGINAL_ISSUE,
                 "Unrecognized original result issue; refusing compatibility projection")
        normalized = copy.deepcopy(original)
        normalized.pop("issues", None)
        projected = copy.deepcopy(result)
        projected.pop("issues", None)
        # The approved compatibility patch changes only the known empty-sink parse field.
        changes = 0
        orig_contracts = {c.get("contract"): c for c in normalized.get("contracts", [])}
        proj_contracts = {c.get("contract"): c for c in projected.get("contracts", [])}
        issue_contracts = {i.get("contract") for i in allowed}
        for contract_name in issue_contracts:
            _require(contract_name in orig_contracts and contract_name in proj_contracts,
                     "Compatibility issue contract is absent")
            before = orig_contracts[contract_name].get("parsed_sinks")
            after = proj_contracts[contract_name].get("parsed_sinks")
            _require(before in (None, "") and after == "no sinks",
                     "Compatibility projection does not match approved no-sinks form")
            orig_contracts[contract_name]["parsed_sinks"] = after
            changes += 1
        _require(changes == 1 and normalized == projected,
                 "Compatibility projection changed fields beyond the approved sink parse")
    else:
        _require(original_path is not None and _sha_path(original_path) == _sha_path(effective_path),
                 "Unprojected original and effective result differ")
    return effective_path, original_path


def _call_response(root: dict, call: dict) -> tuple[Path, dict, str]:
    lineage = root["artifact_lineage"]
    run_path = _verified_record_file(lineage.get("detect_run"), "detect_run", "detect run")
    run_dir = run_path.parent
    number = call.get("number")
    _require(type(number) is int and number > 0, "Invalid selected call number")
    response_path = run_dir / "output/calls" / f"{number:04d}.response.json"
    if response_path.is_symlink() or not response_path.is_file():
        raise ValueError("Selected call response is missing or unsafe")
    response = _json(response_path)
    content = response.get("choices", [{}])[0].get("message", {}).get("content")
    _require(isinstance(content, str), "Selected call response has no text content")
    return response_path, response, content


def _evidence_file(files: dict[str, dict], path: Path, kind: str,
                   expected_sha: str | None = None) -> dict:
    resolved = path.resolve(strict=True)
    rel = resolved.relative_to(ROOT.resolve()).as_posix()
    _canonical_relative(rel, "portable evidence file path")
    raw = resolved.read_bytes()
    digest = _sha_bytes(raw)
    if expected_sha is not None and digest != expected_sha:
        raise ValueError("Portable evidence file hash mismatch: " + rel)
    record = {"path": rel, "sha256": digest, "bytes": len(raw), "kind": kind}
    prior = files.get(rel)
    if prior is not None:
        _require(prior["sha256"] == digest and prior["bytes"] == len(raw),
                 "Conflicting same-path portable evidence")
    else:
        files[rel] = record
    return record


def _validate_run_identity(root: dict, planned: dict, result: dict, status_class: str) -> Path:
    lineage = root.get("artifact_lineage")
    _require(isinstance(lineage, dict), "Root lacks artifact lineage")
    if status_class == "success":
        run_record = lineage.get("detect_run")
        run_path = _verified_record_file(run_record, "detect_run", "detect run")
        run = _json(run_path)
        _require(run.get("mode") == "detect" and result.get("mode") == "detect"
                 and result.get("status") == "completed", "Successful root lacks a completed detection result")
    else:
        run_record = lineage.get("preflight_run")
        run_path = _verified_record_file(run_record, "preflight_run", "preflight run")
        run = _json(run_path)
        _require(run.get("mode") == "preflight" and result.get("mode") == "preflight"
                 and result.get("status") == "preflight_no_model_candidates",
                 "No-candidate root lacks a completed preflight result")
        _require(result.get("preflight_is_detection_result") is False,
                 "Preflight cannot be treated as a detector result")
    for key in ("sample_id", "root_id", "entrypoint", "entrypoint_sha256", "source_tree_sha256",
                "compiler_version", "compiler_sha256", "remappings"):
        _require(run.get(key) == planned.get(key), f"Selected run differs from ready plan at {key}")
    return run_path


def assemble_cases(compat_index: Path, plan: Path, source_map: Path) -> dict:
    """Return complete case bundles plus a separate, host-only source evidence index.

    The host index deliberately includes original case/source paths and must not
    be sent to any model. A Judge packer can use its embedded UTF-8 ``text`` and
    byte count/hash to materialize an immutable artifact store independently.
    ``case_bundles`` retain v9 core fields; report blocks are id/text-forwarded
    by the v9 prompt projector, so their additional neutral identifiers do not
    expose host case paths or IDs.
    """
    compat_index = Path(compat_index).resolve(strict=True)
    plan_path = Path(plan).resolve(strict=True)
    source_map_path = Path(source_map).resolve(strict=True)
    compatibility = _json(compat_index)
    compatibility_manifest = _verify_compatibility_index(compat_index, compatibility)
    plan_doc, source_map_doc, case_by_alias, plan_by_root = _verify_plan(plan_path, source_map_path)
    index_roots = compatibility["roots"]
    _require(len(index_roots) == len(plan_by_root), "Compatibility index is missing/adding planned roots")
    index_by_root = {}
    for row in index_roots:
        _require(isinstance(row, dict), "Compatibility root row must be an object")
        root_id = row.get("root_id")
        _require(ROOT_ID_RE.fullmatch(root_id or "") and root_id not in index_by_root,
                 "Invalid or duplicate root in compatibility index")
        index_by_root[root_id] = row
    _require(set(index_by_root) == set(plan_by_root), "Compatibility index root set differs from frozen plan")

    case_rows = {case["case_id"]: case for case in source_map_doc["cases"]}
    bundled: dict[str, list[dict]] = defaultdict(list)
    portable_files: dict[str, dict] = {}
    portable_roots: dict[str, dict] = {}
    plan_digest, source_map_digest, compat_digest = _sha_path(plan_path), _sha_path(source_map_path), _sha_path(compat_index)
    _evidence_file(portable_files, compat_index, "compatibility_index", compat_digest)
    _evidence_file(portable_files, compat_index.parent / "compatibility-manifest.json", "compatibility_manifest")
    _evidence_file(portable_files, plan_path, "ready_plan", plan_digest)
    _evidence_file(portable_files, source_map_path, "source_map", source_map_digest)
    taint_total = tx_total = call_total = 0
    for root_id, planned in plan_by_root.items():
        row = index_by_root[root_id]
        sample_id = planned["sample_id"]
        mapped_case = case_by_alias[sample_id]
        case_id = mapped_case["case_id"]
        _require(row.get("sample_id") == sample_id, "Root sample_id differs from ready plan")
        status_class = row.get("status_class")
        if status_class == "success":
            _require(row.get("status") == "completed", "Failed/pending root cannot enter the case bundle")
        elif status_class == "no_candidates":
            _require(row.get("status") == "completed_without_model_calls", "Incomplete no-candidate root")
        else:
            raise ValueError(f"Failed/pending root cannot enter the case bundle: {root_id}")
        effective_record = row.get("effective_result")
        _require(isinstance(effective_record, dict), "Root lacks effective result")
        if effective_record.get("kind") == "no_candidates_evidence":
            _require(status_class == "no_candidates", "No-candidate result kind/status mismatch")
        elif effective_record.get("kind") not in {"original_detector_result", "derived_compatibility_result"}:
            raise ValueError("Unexpected effective result kind")
        effective_path = _resolve_effective(compat_index, effective_record)
        result = _json(effective_path)
        original_path = None
        if effective_record.get("kind") != "no_candidates_evidence":
            original_record = row.get("original_result")
            original_path = _verified_record_file(original_record, "detector_result", "original result")
        elif row.get("original_result") is not None:
            original_path = _verified_record_file(row["original_result"], "detector_result", "preflight original result")
        _verify_original_effective(compat_index, row, result, compatibility_manifest)
        selected_run_path = _validate_run_identity(row, planned, result, status_class)
        _require(result.get("issues") == [], "Effective result has unresolved issues")

        actual_input = selected_run_path.parent / "input"
        _require(actual_input.is_dir() and not actual_input.is_symlink(),
                 f"Selected run lacks a frozen actual input tree for {root_id}")
        _require(_tree_sha256(actual_input) == planned["source_tree_sha256"],
                 f"Actual selected input tree differs from ready plan for {root_id}")
        context_files = _read_tree(actual_input, root_id)
        for item in context_files:
            input_path = actual_input / item["path"]
            item["host_path"] = input_path.resolve().relative_to(ROOT.resolve()).as_posix()
            _evidence_file(portable_files, input_path, "selected_input_source", item["sha256"])
        entrypoint = planned["entrypoint"]
        primary_matches = [item for item in context_files if item["path"] == entrypoint]
        _require(len(primary_matches) == 1 and primary_matches[0]["sha256"] == planned["entrypoint_sha256"],
                 "Registered protocol entrypoint is absent from compiled context")
        protocol_source = planned["_source_record"]
        bundled[case_id].append({
            "root_id": root_id, "sample_id": sample_id, "entrypoint": entrypoint,
            "entrypoint_sha256": planned["entrypoint_sha256"], "source_tree_sha256": planned["source_tree_sha256"],
            "compiler_version": planned["compiler_version"], "source_record": protocol_source,
            "context_files": context_files, "result": result, "effective_path": effective_path,
            "original_path": original_path, "effective_record": effective_record,
            "original_record": row.get("original_result"), "lineage": row["artifact_lineage"],
            "status_class": status_class, "selected_attempt": row.get("selected_attempt"),
            "selected_run_path": selected_run_path, "actual_input": actual_input,
        })
        portable_roots[root_id] = {"root_id": root_id, "sample_id": sample_id,
            "selected_attempt": row.get("selected_attempt"), "status_class": status_class,
            "artifact_lineage": copy.deepcopy(row["artifact_lineage"]),
            "effective_result": _evidence_file(portable_files, effective_path, "effective_result",
                                                 effective_record["sha256"]),
            "original_result": (_evidence_file(portable_files, original_path, "original_result",
                                                row["original_result"]["sha256"])
                                if original_path is not None else None),
            "input_files": [{"path": item["host_path"], "sha256": item["sha256"], "bytes": item["bytes"]}
                            for item in context_files]}
        for key in ("preflight_run", "preflight_result", "preflight_host_result",
                    "detect_run", "detect_result", "detect_host_result"):
            artifact = row["artifact_lineage"].get(key)
            if isinstance(artifact, dict) and artifact.get("exists") is True:
                artifact_path = _verified_record_file(artifact, key, key)
                _evidence_file(portable_files, artifact_path, key, artifact.get("sha256"))

    case_bundles = []
    source_evidence_cases = []
    for case_id in sorted(case_rows):
        mapped_case = case_rows[case_id]
        roots = bundled.get(case_id, [])
        _require(roots, f"Case has no planned report roots: {case_id}")
        expected_sources = {(source["relative_path"], source["sha256"])
                            for source in mapped_case["sources"]}
        actual_sources = {(root["source_record"]["relative_path"], root["entrypoint_sha256"]) for root in roots}
        _require(actual_sources == expected_sources, f"Case source roots are incomplete: {case_id}")
        roots.sort(key=lambda item: item["root_id"])
        public_sources: dict[str, dict] = {}
        blocks: list[dict] = []
        root_provenance = []
        source_index_roots = []
        for root in roots:
            protocol_source = root["source_record"]
            public_path = protocol_source["relative_path"]
            entrypoint_file = next(f for f in root["context_files"] if f["path"] == root["entrypoint"])
            previous = public_sources.get(public_path)
            if previous is not None:
                _require(previous["sha256"] == entrypoint_file["sha256"] and previous["text"] == entrypoint_file["text"],
                         "Conflicting same-path protocol sources within case")
            else:
                public_sources[public_path] = {"path": public_path, "sha256": entrypoint_file["sha256"],
                                               "text": entrypoint_file["text"]}

            result = root["result"]
            contracts = result.get("contracts")
            _require(isinstance(contracts, list), "Effective result contracts must be a list")
            calls = result.get("calls")
            _require(isinstance(calls, list), "Effective result calls must be a list")
            call_by_number = {}
            selected_calls = []
            for call in calls:
                _require(isinstance(call, dict) and call.get("status") == "completed",
                         "Selected call is pending or failed")
                number = call.get("number")
                _require(type(number) is int and number > 0 and number not in call_by_number,
                         "Selected call number is invalid/duplicate")
                response_path, response, content = _call_response({"artifact_lineage": root["lineage"]}, call)
                response_sha = _sha_path(response_path)
                _evidence_file(portable_files, response_path, "selected_model_response", response_sha)
                call_by_number[number] = {"call": call, "response_path": response_path,
                                          "response": response, "content": content,
                                          "response_sha256": response_sha}
                selected_calls.append({"number": number, "contract": call.get("contract"),
                    "stage": call.get("stage"), "response_path": str(response_path.relative_to(ROOT)),
                    "response_sha256": response_sha, "response_content_sha256": _sha_bytes(content.encode("utf-8")),
                    "response_bytes": response_path.stat().st_size, "status": call["status"]})
                call_total += 1
            for contract in contracts:
                _require(isinstance(contract, dict) and isinstance(contract.get("contract"), str),
                         "Malformed result contract")
                contract_name = contract["contract"]
                identity = f"{root['root_id']}::{root['source_record']['relative_path']}::{contract_name}"
                if contract.get("taint_report"):
                    matching = [entry for entry in call_by_number.values()
                                if entry["call"].get("contract") == contract_name
                                and entry["call"].get("stage") == "taint"]
                    _require(len(matching) == 1, "Taint report has no unique completed model call")
                    response = matching[0]
                    _require(response["content"] == contract["taint_report"],
                             "Taint report differs from its original saved model response")
                    block_id = f"B-{len(blocks) + 1}"
                    blocks.append({"id": block_id, "text": contract["taint_report"], "kind": "taint_final",
                                   "contract": identity, "source": root["source_record"]["relative_path"],
                                   "source_mapping": contract.get("source_mapping"), "root_id": root["root_id"]})
                    root["taint_block_count"] = root.get("taint_block_count", 0) + 1
                    root["block_lineage"] = root.get("block_lineage", []) + [{
                        "block_id": block_id, "kind": "taint_final", "contract": contract_name,
                        "source": root["source_record"]["relative_path"], "response_path": str(response["response_path"].relative_to(ROOT)),
                        "response_sha256": response["response_sha256"],
                        "response_content_sha256": _sha_bytes(response["content"].encode("utf-8")),
                        "effective_result_sha256": root["effective_record"]["sha256"],
                        "original_result_sha256": (root["original_record"] or {}).get("sha256"),
                    }]
                    taint_total += 1
                tx_reports = contract.get("tx_origin_reports") or []
                _require(isinstance(tx_reports, list) and all(isinstance(name, str) for name in tx_reports),
                         "Malformed static tx.origin reports")
                if tx_reports:
                    text = "--Tx.origin Vulnerability--:\n" + "".join(
                        f"{{Function: {name}, Explanation: Uses tx.origin as condition.}}\n" for name in tx_reports)
                    block_id = f"B-{len(blocks) + 1}"
                    blocks.append({"id": block_id, "text": text, "kind": "tx_origin_final",
                                   "contract": identity, "source": root["source_record"]["relative_path"],
                                   "source_mapping": contract.get("source_mapping"), "root_id": root["root_id"]})
                    root["block_lineage"] = root.get("block_lineage", []) + [{
                        "block_id": block_id, "kind": "tx_origin_final", "contract": contract_name,
                        "source": root["source_record"]["relative_path"], "rule_id": "upstream-v9-tx-origin-render-v1",
                        "effective_result_sha256": root["effective_record"]["sha256"],
                        "original_result_sha256": (root["original_record"] or {}).get("sha256"),
                    }]
                    tx_total += 1
            root_provenance.append({
                "root_id": root["root_id"], "sample_id": root["sample_id"],
                "case_id": case_id, "selected_attempt": root["selected_attempt"],
                "status_class": root["status_class"], "registered_source_path": protocol_source.get("original_path"),
                "source_relative_path": protocol_source["relative_path"], "entrypoint_sha256": root["entrypoint_sha256"],
                "source_tree_sha256": root["source_tree_sha256"], "compiler_version": root["compiler_version"],
                "original_result": root["original_record"], "effective_result": root["effective_record"],
                "artifact_lineage": root["lineage"], "selected_calls": selected_calls,
                "report_block_lineage": root.get("block_lineage", []),
            })
            portable_roots[root["root_id"]]["selected_calls"] = selected_calls
            portable_roots[root["root_id"]]["report_block_lineage"] = root.get("block_lineage", [])
            source_index_roots.append({
                "root_id": root["root_id"], "sample_id": root["sample_id"], "case_id": case_id,
                "selected_attempt": root["selected_attempt"], "status_class": root["status_class"],
                "artifact_lineage": copy.deepcopy(root["lineage"]),
                "effective_result": copy.deepcopy(portable_roots[root["root_id"]]["effective_result"]),
                "original_result": copy.deepcopy(portable_roots[root["root_id"]]["original_result"]),
                "selected_calls": copy.deepcopy(selected_calls),
                "report_block_lineage": copy.deepcopy(root.get("block_lineage", [])),
                "registered_source": {"path": protocol_source.get("original_path"),
                                       "relative_path": protocol_source["relative_path"],
                                       "sha256": protocol_source["sha256"]},
                "source_tree_sha256": root["source_tree_sha256"],
                "files": [{"path": item["host_path"], "bundle_path": item["bundle_path"],
                           "relative_path": item["path"], "sha256": item["sha256"], "bytes": item["bytes"]}
                          for item in root["context_files"]],
            })

        case_blocks = blocks
        case_rootids = {item["root_id"] for item in roots}
        _require(len(case_rootids) == len(roots), "Case contains duplicate root identities")
        compiler_versions = sorted({root["compiler_version"] for root in roots})
        bundle = {
            "schema_version": 1, "case_id": case_id, "sample_id": mapped_case["opaque_alias"],
            "detector_run_id": "exp11-sink-format-compat-v1",
            "report_blocks": case_blocks, "sources": [public_sources[key] for key in sorted(public_sources)],
            "references": [], "reference_registry": [],
            "gt_readiness": {"status": "not_ready", "total": 0, "accepted": 0, "withheld": 0,
                             "accepted_review_statuses": []},
            "neutral_context": "Solidity compiler version used by the detector: " + ", ".join(compiler_versions) + ".",
            "case_complete": True,
            "detector_roots": sorted(case_rootids),
            "provenance": {"host_only": True, "case_id": case_id,
                "plan_sha256": plan_digest, "source_map_sha256": source_map_digest,
                "compat_index_sha256": compat_digest, "root_ids": sorted(case_rootids),
                # These are stable case-level aggregate identities, not hashes
                # of any one detector file. Their canonical inputs are the
                # sorted root/run and result-reference records below.
                "detector_manifest_sha256": _canonical_json_sha256(sorted(({
                    "root_id": row["root_id"], "run": {
                        "path": (row["artifact_lineage"].get("detect_run") or
                                 row["artifact_lineage"].get("preflight_run", {})).get("path"),
                        "sha256": (row["artifact_lineage"].get("detect_run") or
                                   row["artifact_lineage"].get("preflight_run", {})).get("sha256"),
                    }} for row in root_provenance), key=lambda item: item["root_id"])),
                "detector_result_sha256": _canonical_json_sha256(sorted(({
                    "root_id": row["root_id"],
                    "effective": {"path": row["effective_result"].get("path"),
                                  "sha256": row["effective_result"].get("sha256")},
                    "original": ({"path": row["original_result"].get("path"),
                                  "sha256": row["original_result"].get("sha256")}
                                 if row["original_result"] else None),
                } for row in root_provenance), key=lambda item: item["root_id"])),
                "source_index_sha256": source_map_digest,
                "roots": root_provenance},
        }
        case_bundles.append(bundle)
        source_evidence_cases.append({"case_id": case_id, "case_complete": True,
            "expected_root_count": len(roots), "root_ids": sorted(case_rootids), "roots": source_index_roots})

    _require(len(case_bundles) == len(case_rows), "Not every included case produced a complete bundle")
    _require(len(index_roots) == len(plan_by_root) == sum(len(c["roots"]) for c in source_evidence_cases),
             "Source evidence index does not cover every planned root")
    # The frozen experiment has 225 Taint responses, 44 explicit no-vulnerability
    # responses included among them, and 13 static tx.origin report blocks.
    # Do not silently lose or add reports when a compatibility index changes.
    _require(taint_total == 225, f"Expected 225 preserved Taint reports, got {taint_total}")
    _require(tx_total == 13, f"Expected 13 tx.origin report groups, got {tx_total}")
    _require(call_total == 549, f"Expected 549 selected model calls, got {call_total}")
    return {
        "schema_version": 1,
        "case_bundles": case_bundles,
        "source_evidence_index": {
            "schema_version": 1, "host_only": True,
            "inputs": {"compat_index": str(compat_index.relative_to(ROOT)), "compat_index_sha256": compat_digest,
                       "plan": str(plan_path.relative_to(ROOT)), "plan_sha256": plan_digest,
                       "source_map": str(source_map_path.relative_to(ROOT)), "source_map_sha256": source_map_digest},
            "root_count": len(plan_by_root), "case_count": len(case_bundles),
            "selected_call_count": call_total, "taint_report_count": taint_total,
            "tx_origin_report_count": tx_total, "report_block_count": taint_total + tx_total,
            "files": [portable_files[key] for key in sorted(portable_files)],
            "roots": [portable_roots[key] for key in sorted(portable_roots)],
            "cases": source_evidence_cases,
        },
    }


def verify_case_reports(bundle: dict, case_lineage: dict, load_artifact) -> bool:
    """Rebuild and verify report blocks using only portable artifact references.

    ``load_artifact(path)`` must return the original artifact bytes for a
    repository-relative path. This function verifies effective-result hashes,
    saved Taint response hashes/content, and the frozen static tx.origin
    rendering. It does not interpret vulnerability semantics or use ground
    truth. ``case_lineage`` is one row from ``source_evidence_index.cases``.
    """
    _require(bundle.get("case_id") == case_lineage.get("case_id"),
             "Bundle and case lineage identity mismatch")
    roots = case_lineage.get("roots")
    _require(isinstance(roots, list) and roots, "Case lineage has no roots")

    def load_ref(ref: dict, label: str) -> bytes:
        _require(isinstance(ref, dict) and isinstance(ref.get("path"), str)
                 and SHA256_RE.fullmatch(ref.get("sha256", "")), f"Invalid {label} reference")
        raw = load_artifact(ref["path"])
        _require(isinstance(raw, bytes), f"Artifact loader must return bytes for {label}")
        _require(_sha_bytes(raw) == ref["sha256"], f"{label} artifact hash mismatch")
        if "bytes" in ref:
            _require(len(raw) == ref["bytes"], f"{label} artifact size mismatch")
        return raw

    expected: list[tuple[str, str, str, str]] = []
    seen_roots = set()
    for root in roots:
        _require(isinstance(root, dict), "Malformed case root lineage")
        root_id = root.get("root_id")
        _require(ROOT_ID_RE.fullmatch(root_id or "") and root_id not in seen_roots,
                 "Invalid/duplicate root in case lineage")
        seen_roots.add(root_id)
        _require(root.get("status_class") in {"success", "no_candidates"},
                 "Case lineage contains an incomplete root")
        ref = root.get("effective_result")
        result_bytes = load_ref(ref, "effective result")
        result = json.loads(result_bytes.decode("utf-8"))
        _require(result.get("issues") == [], "Effective result has unresolved issues")
        source = root.get("registered_source", {}).get("relative_path")
        _require(isinstance(source, str) and source, "Root has no registered source path")
        calls = root.get("selected_calls")
        _require(isinstance(calls, list), "Root has no selected-call lineage")
        contracts = result.get("contracts")
        _require(isinstance(contracts, list), "Effective result has malformed contracts")
        for contract in contracts:
            name = contract.get("contract")
            _require(isinstance(name, str), "Effective result has malformed contract identity")
            if contract.get("taint_report"):
                matched = [call for call in calls if call.get("contract") == name
                           and call.get("stage") == "taint" and call.get("status") == "completed"]
                _require(len(matched) == 1, "Taint report lacks a unique selected call")
                call = matched[0]
                response = load_ref({"path": call.get("response_path"),
                                     "sha256": call.get("response_sha256"),
                                     "bytes": call.get("response_bytes")}, "Taint response")
                content_sha = call.get("response_content_sha256")
                _require(SHA256_RE.fullmatch(content_sha or ""), "Invalid response content hash")
                response_doc = json.loads(response.decode("utf-8"))
                content = response_doc.get("choices", [{}])[0].get("message", {}).get("content")
                _require(isinstance(content, str) and _sha_bytes(content.encode("utf-8")) == content_sha,
                         "Saved Taint response content hash mismatch")
                _require(content == contract["taint_report"], "Taint report differs from saved response")
                expected.append((root_id, source, name, content))
            tx_reports = contract.get("tx_origin_reports") or []
            _require(isinstance(tx_reports, list) and all(isinstance(item, str) for item in tx_reports),
                     "Malformed tx.origin report data")
            if tx_reports:
                text = "--Tx.origin Vulnerability--:\n" + "".join(
                    f"{{Function: {fn}, Explanation: Uses tx.origin as condition.}}\n" for fn in tx_reports)
                expected.append((root_id, source, name, text))

    blocks = bundle.get("report_blocks")
    _require(isinstance(blocks, list), "Bundle has no report blocks")
    actual = []
    for block in blocks:
        identity = block.get("contract", "")
        prefix = next((root_id + "::" + source + "::" for root_id, source, _, _ in expected
                       if identity.startswith(root_id + "::" + source + "::")), None)
        _require(prefix is not None, "Report block contract identity is absent from case lineage")
        root_id, source, _ = prefix.split("::", 2)
        contract_name = identity[len(prefix):]
        _require(block.get("root_id") == root_id and block.get("source") == source
                 and isinstance(block.get("text"), str), "Report block identity mismatch")
        actual.append((root_id, source, contract_name, block["text"]))
    _require(len(actual) == len(expected) and sorted(actual) == sorted(expected),
             "Bundle report blocks differ from source artifacts")
    return True
