#!/usr/bin/env python3
"""Expand the two-pass hand-authored oracle into authorization-path-v1.

This tool is evaluation-only.  It deliberately reads GT references and must
never be imported by the request builder or runner.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
SPEC = HERE / "evaluation" / "oracle-pass1" / "oracle-spec-v1.json"
REVIEWS = HERE / "evaluation" / "oracle-pass2" / "reviews-v1.json"
REGISTRY = HERE / "evaluation" / "sample-registry.json"
DATASET = ROOT / "datasets" / "manifest.json"
INPUT_INDEX = HERE / "inputs" / "index.json"
PASS1 = HERE / "evaluation" / "oracle-pass1" / "expanded"
FROZEN = HERE / "evaluation" / "frozen" / "oracles"


class OracleError(ValueError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_frozen(path: Path, value: Any) -> None:
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    freeze_record = HERE / "evaluation" / "frozen" / "freeze-record.json"
    if freeze_record.exists() and path.exists() and path.read_bytes() != data:
        raise OracleError(f"frozen artifact differs: {path}")
    path.write_bytes(data)


def _schema_module():
    path = HERE / "tools" / "schema.py"
    spec = importlib.util.spec_from_file_location("ac14_schema", path)
    if spec is None or spec.loader is None:
        raise OracleError("schema module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules["ac14_schema"] = module
    spec.loader.exec_module(module)
    return module


def _display(path: str) -> str:
    if not path.startswith("buggy/"):
        raise OracleError(f"oracle evidence is not buggy source: {path}")
    return path[len("buggy/"):]


def _evidence_map(case: dict[str, Any], finding_id: str) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    case_json = ROOT / case["directory"] / "description" / "case.json"
    metadata = _read(case_json)
    detail = metadata.get("evaluation_reference", {}).get("details")
    if not isinstance(detail, str):
        raise OracleError(f"missing evaluation detail: {case['case_id']}")
    path = case_json.parent / detail
    asset_path = str(path.relative_to(ROOT))
    asset = next((item for item in case.get("assets", []) if item.get("path") == asset_path), None)
    if asset is None or sha256(path.read_bytes()) != asset.get("sha256"):
        raise OracleError(f"evaluation reference hash mismatch: {case['case_id']}")
    reference = _read(path)
    matches = [item for item in reference["findings"] if item["id"] == finding_id]
    if len(matches) != 1:
        raise OracleError(f"finding identity mismatch: {case['case_id']} {finding_id}")
    finding = matches[0]
    evidence = {item["id"]: item for item in finding.get("evidence", []) if item.get("kind") == "source"}
    return finding, evidence


def _ref(evidence: dict[str, Any], source_texts: dict[str, str]) -> dict[str, Any]:
    required = ("path", "start_line", "end_line", "quote")
    if any(key not in evidence for key in required):
        raise OracleError(f"incomplete source evidence: {evidence.get('id')}")
    file = _display(evidence["path"])
    if file not in source_texts:
        matches = [name for name, text in source_texts.items()
                   if sha256(text.encode()) == evidence.get("sha256")]
        if len(matches) != 1:
            raise OracleError(f"cannot bind evidence source to model-visible file: {evidence.get('id')}")
        file = matches[0]
    ref = {"file": file, "start_line": evidence["start_line"], "end_line": evidence["end_line"], "quote": evidence["quote"]}
    lines = source_texts[file].splitlines()
    actual = "\n".join(lines[ref["start_line"] - 1:ref["end_line"]])
    if actual != ref["quote"]:
        raise OracleError(f"reference quote mismatch: {file}:{ref['start_line']}-{ref['end_line']}")
    return ref


def _refs(ids: list[Any], evidence: dict[str, dict[str, Any]], source_texts: dict[str, str]) -> list[dict[str, Any]]:
    result = []
    seen = set()
    for identity in ids:
        if isinstance(identity, str):
            if identity not in evidence:
                raise OracleError(f"unknown source evidence: {identity}")
            item = _ref(evidence[identity], source_texts)
        elif isinstance(identity, dict) and set(identity) == {"file", "start_line", "end_line"}:
            file = identity["file"]
            if file not in source_texts:
                raise OracleError(f"unknown source file in manual range: {file}")
            lines = source_texts[file].splitlines()
            start, end = identity["start_line"], identity["end_line"]
            if not isinstance(start, int) or not isinstance(end, int) or start < 1 or end < start or end > len(lines):
                raise OracleError(f"invalid manual source range: {file}:{start}-{end}")
            item = {"file": file, "start_line": start, "end_line": end, "quote": "\n".join(lines[start - 1:end])}
        else:
            raise OracleError(f"invalid evidence selector: {identity!r}")
        key = (item["file"], item["start_line"], item["end_line"])
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def _relation(item: dict[str, Any], evidence: dict[str, dict[str, Any]], texts: dict[str, str]) -> dict[str, Any]:
    return {
        "authorized_principals": item["principals"],
        "authority_basis": item["basis"],
        "relation": item["relation"],
        "enforced_at_frames": item["frames"],
        "evidence_kind": item["evidence_kind"],
        "source_refs": _refs(item.get("evidence", []), evidence, texts),
    }


def _expand_claim(spec: dict[str, Any], evidence: dict[str, dict[str, Any]], texts: dict[str, str]) -> dict[str, Any]:
    effect_id = spec["effect"].get("id", "effect-1")
    frames = []
    for order, item in enumerate(spec["frames"], 1):
        refs = _refs(item["evidence"], evidence, texts)
        guards = [{
            "expression": guard["expression"],
            "status": guard["status"],
            "meaning": guard["meaning"],
            "source_refs": _refs(guard.get("evidence", []), evidence, texts),
        } for guard in item.get("guards", [])]
        frames.append({
            "frame_id": item["id"],
            "order": order,
            "path_id": item.get("path", "observed"),
            "path_order": item.get("path_order", order),
            "trace_role": item.get("role", "observed_path"),
            "file": refs[0]["file"],
            "contract": item["contract"],
            "function": item["function"],
            "call_kind": item["kind"],
            "caller_expression": item["caller"],
            "callee_expression": item["callee"],
            "argument_bindings": [{
                "parameter": binding["parameter"],
                "bound_expression": binding["expression"],
                "meaning": binding["meaning"],
            } for binding in item.get("bindings", [])],
            "guards": guards,
            "effects": [effect_id],
            "source_refs": refs,
        })
    by_frame = {item["frame_id"]: item for item in frames}
    entrypoints = []
    for identity in spec["entry_frames"]:
        frame = by_frame[identity]
        entrypoints.append({
            "frame_id": identity,
            "path_id": frame["path_id"],
            "file": frame["file"],
            "contract": frame["contract"],
            "function": frame["function"],
            "external_reachability": spec.get("entry_reachability", {}).get(identity, "public or external source entry"),
            "source_refs": frame["source_refs"],
        })
    principals = [{
        "principal_id": item["id"],
        "role": item["role"],
        "address_expression": item["expression"],
        "binding": item["binding"],
        "source_refs": _refs(item.get("evidence", []), evidence, texts),
    } for item in spec["principals"]]
    protected = spec["protected_object"]
    effect = spec["effect"]
    return {
        "claim_id": spec["claim_id"],
        "direction": spec["direction"],
        "entrypoints": entrypoints,
        "principals": principals,
        "protected_object": {
            "object_id": protected.get("id", "object-1"),
            "object_kind": protected["kind"],
            "description": protected["description"],
            "owner_or_controller": protected["controller"],
            "source_refs": _refs(protected["evidence"], evidence, texts),
        },
        "effect": {
            "effect_id": effect_id,
            "operation": effect["operation"],
            "target": effect["target"],
            "before": effect["before"],
            "after": effect["after"],
            "source_refs": _refs(effect["evidence"], evidence, texts),
        },
        "call_trace": frames,
        "expected_authorization": _relation(spec["expected"], evidence, texts),
        "observed_authorization": _relation(spec["observed"], evidence, texts),
        "violation": spec["violation"],
        "preconditions": [{
            "kind": item["kind"],
            "statement": item["statement"],
            "evidence_status": item["status"],
            "source_refs": _refs(item.get("evidence", []), evidence, texts),
        } for item in spec.get("preconditions", [])],
        "call_context": spec["context"],
        "benign_boundary": {
            "scenario": spec["benign"]["scenario"],
            "why_benign_or_nearest_safe_neighbor": spec["benign"]["why"],
            "distinguishing_conditions": spec["benign"]["conditions"],
            "source_refs": _refs(spec["benign"].get("evidence", []), evidence, texts),
        },
        "evidence_ceiling": spec["ceiling"],
        "source_refs": _refs(spec["source_evidence"], evidence, texts),
        "assumptions": spec.get("assumptions", []),
        "uncertainties": spec.get("uncertainties", []),
        "missing_evidence": spec.get("missing_evidence", []),
    }


def build(root: Path = ROOT, here: Path = HERE) -> dict[str, Any]:
    global ROOT, HERE, SPEC, REVIEWS, REGISTRY, DATASET, INPUT_INDEX, PASS1, FROZEN
    ROOT, HERE = Path(root).resolve(), Path(here).resolve()
    SPEC = HERE / "evaluation" / "oracle-pass1" / "oracle-spec-v1.json"
    REVIEWS = HERE / "evaluation" / "oracle-pass2" / "reviews-v1.json"
    REGISTRY = HERE / "evaluation" / "sample-registry.json"
    DATASET = ROOT / "datasets" / "manifest.json"
    INPUT_INDEX = HERE / "inputs" / "index.json"
    PASS1 = HERE / "evaluation" / "oracle-pass1" / "expanded"
    FROZEN = HERE / "evaluation" / "frozen" / "oracles"
    schema = _schema_module()
    manifest = _read(HERE / "manifest.json")
    dataset_bytes = DATASET.read_bytes()
    if sha256(dataset_bytes) != manifest["dataset"]["manifest_sha256"]:
        raise OracleError("dataset manifest differs from frozen identity")
    cases = {item["case_id"]: item for item in json.loads(dataset_bytes)["cases"]}
    registry = {item["sample_id"]: item for item in _read(REGISTRY)["samples"]}
    specs = {item["sample_id"]: item for item in _read(SPEC)["samples"]}
    reviews = {item["sample_id"]: item for item in _read(REVIEWS)["samples"]}
    inputs = {item["sample_id"]: item for item in _read(INPUT_INDEX)["groups"]}
    expected = {item["sample_id"] for item in manifest["groups"]}
    if set(registry) != expected or set(specs) != expected or set(reviews) != expected or set(inputs) != expected:
        raise OracleError("sample identities differ across manifest, registry, two passes, or inputs")
    summary = {"sample_count": 0, "claim_count": 0, "development": 0, "validation": 0, "cross_boundary": 0, "oracle_sha256": {}}
    for sample_id in sorted(expected):
        host = registry[sample_id]
        case = cases[host["case_id"]]
        finding, evidence = _evidence_map(case, host["finding_id"])
        scope = _read(ROOT / inputs[sample_id]["scope_path"])
        texts = {}
        for source in scope["sources"]:
            content = (ROOT / source["registered_path"]).read_text(encoding="utf-8")
            texts[source["display_name"]] = content
        review = reviews[sample_id]
        if review.get("decision") != "confirmed" or review.get("source_reviewed") is not True or not review.get("review_note"):
            raise OracleError(f"second pass incomplete: {sample_id}")
        document = {
            "interface_version": schema.INTERFACE_VERSION,
            "status": "completed",
            "reviewed_sources": [{
                "file": item["display_name"],
                "sha256": item["sha256"],
                "scope_role": "target_with_dependency_only_sections" if (item.get("target_scope") or {}).get("dependency_only_sections") else "audit_target",
            } for item in scope["sources"]],
            "claims": [_expand_claim(item, evidence, texts) for item in specs[sample_id]["claims"]],
            "unresolved_boundaries": [{
                "boundary_id": item["id"],
                "question": item["question"],
                "needed_evidence": item["needed_evidence"],
                "source_refs": _refs(item.get("evidence", []), evidence, texts),
            } for item in specs[sample_id].get("unresolved", [])],
            "coverage_summary": specs[sample_id]["coverage_summary"],
        }
        required = {key: set(value) for key, value in review["required_frames"].items()}
        actual = {claim["claim_id"]: {frame["frame_id"] for frame in claim["call_trace"]} for claim in document["claims"]}
        if required != actual:
            raise OracleError(f"second-pass required-frame inventory differs: {sample_id}")
        schema.validate_document(document, texts)
        pass1_path = PASS1 / f"{sample_id}.json"
        frozen_path = FROZEN / f"{sample_id}.json"
        _write_frozen(pass1_path, document)
        _write_frozen(frozen_path, document)
        summary["sample_count"] += 1
        summary["claim_count"] += len(document["claims"])
        summary[host["split"]] += 1
        summary["cross_boundary"] += int(host["cross_boundary"])
        summary["oracle_sha256"][sample_id] = sha256(frozen_path.read_bytes())
    _write_frozen(HERE / "evaluation" / "frozen" / "oracle-index.json", summary)
    return summary


def main() -> int:
    print(json.dumps(build(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
