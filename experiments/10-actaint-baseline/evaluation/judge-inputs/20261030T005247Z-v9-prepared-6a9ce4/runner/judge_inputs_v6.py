"""V6 evaluation identity, calibration isolation, and reference-card validation.

This module is intentionally separate from the frozen v1-v5 judge implementation.
It does not call a model or read live dataset labels.
"""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re
from pathlib import Path
from typing import Any


SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ALLOWED_TARGET_SPLITS = {"test", "development", "calibration"}


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _text(value: Any, name: str) -> str:
    _require(isinstance(value, str) and bool(value.strip()), f"{name} must be nonempty text")
    return value


def _sha(value: Any, name: str) -> str:
    _require(isinstance(value, str) and SHA256_RE.fullmatch(value) is not None,
             f"{name} must be a lowercase SHA-256")
    return value


def _list(value: Any, name: str) -> list:
    _require(isinstance(value, list), f"{name} must be a list")
    return value


def _keys(value: Any, required: set[str], optional: set[str] = frozenset()) -> None:
    _require(isinstance(value, dict), "Expected an object")
    _require(required <= set(value) and set(value) <= required | set(optional),
             f"Unexpected object fields: required={sorted(required)}, optional={sorted(optional)}")


def _solidity_tokens(source: str) -> list[str]:
    """Tokenize Solidity enough to ignore comments and formatting safely.

    Whitespace is discarded between lexical tokens, while strings and token
    boundaries are preserved. This avoids treating ``uint x`` and ``uintx`` as
    identical and avoids deleting comment-like text inside string literals.
    """
    tokens: list[str] = []
    i = 0
    n = len(source)
    operators = (
        "<<=", ">>=", "**=", "...", "=>", "==", "!=", "<=", ">=", "++", "--",
        "&&", "||", "<<", ">>", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=",
        "**", "->",
    )
    while i < n:
        char = source[i]
        if char.isspace():
            i += 1
            continue
        if source.startswith("//", i):
            newline = source.find("\n", i + 2)
            i = n if newline < 0 else newline + 1
            continue
        if source.startswith("/*", i):
            end = source.find("*/", i + 2)
            _require(end >= 0, "Unterminated Solidity block comment")
            i = end + 2
            continue
        if char in {'"', "'"}:
            quote = char
            start = i
            i += 1
            escaped = False
            closed = False
            while i < n:
                current = source[i]
                i += 1
                if escaped:
                    escaped = False
                elif current == "\\":
                    escaped = True
                elif current == quote:
                    closed = True
                    break
            _require(closed, "Unterminated Solidity string literal")
            tokens.append(source[start:i])
            continue
        if char.isalpha() or char in "_$" or ord(char) >= 128:
            start = i
            i += 1
            while i < n and (source[i].isalnum() or source[i] in "_$" or ord(source[i]) >= 128):
                i += 1
            tokens.append(source[start:i])
            continue
        if char.isdigit():
            start = i
            i += 1
            while i < n and (source[i].isalnum() or source[i] in "_."):
                i += 1
            tokens.append(source[start:i])
            continue
        operator = next((op for op in operators if source.startswith(op, i)), None)
        if operator:
            tokens.append(operator)
            i += len(operator)
        else:
            tokens.append(char)
            i += 1
    return tokens


def normalized_solidity_fingerprint(source: str) -> str:
    """Return a SHA-256 of comment-free, whitespace-insensitive Solidity tokens."""
    _require(isinstance(source, str), "Solidity source must be text")
    canonical = "\x1f".join(_solidity_tokens(source))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _metadata_layers(snapshot_case: dict | None) -> list[dict]:
    if not isinstance(snapshot_case, dict):
        return []
    layers = [snapshot_case]
    for key in ("metadata", "case", "project_metadata"):
        value = snapshot_case.get(key)
        if isinstance(value, dict):
            layers.append(value)
    return layers


def _slug(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).casefold()


def _derive_project_id(snapshot_case: dict | None) -> str | None:
    layers = _metadata_layers(snapshot_case)
    for layer in layers:
        value = layer.get("project_id")
        if isinstance(value, str) and value.strip():
            return f"project-id:{_slug(value)}"
    for layer in layers:
        value = layer.get("project") or layer.get("project_name") or layer.get("protocol_name") or layer.get("protocol")
        if isinstance(value, str) and value.strip():
            return f"project:{_slug(value)}"
    for layer in layers:
        for key in ("protocol_address", "contract_address", "address"):
            value = layer.get(key)
            if isinstance(value, str) and value.strip():
                return f"address:{_slug(value)}"
    for layer in layers:
        value = layer.get("audit") or layer.get("contest")
        if isinstance(value, str) and value.strip():
            return f"audit:{_slug(value)}"
    return None


def _source_rows(bundle: dict, snapshot_case: dict | None) -> list[dict]:
    rows = bundle.get("sources") if isinstance(bundle, dict) else None
    if isinstance(rows, list) and rows:
        return rows
    for layer in _metadata_layers(snapshot_case):
        source_files = layer.get("source_files")
        if isinstance(source_files, list):
            return source_files
    return []


def build_identity(bundle: dict, snapshot_case: dict | None, split: str = "test",
                   project_id: str | None = None) -> dict:
    """Build stable evaluation identity from frozen bundle and snapshot metadata.

    An explicit project_id wins. Source hashes are recomputed whenever source
    text is available, and any supplied hash is checked against that text. When
    no canonical project_id exists, normalized project/protocol names precede
    addresses and audit/contest IDs so one project across multiple contests is
    held out together. Name normalization only handles case and whitespace;
    aliases cannot be inferred reliably, so provide --project-id to unify them.
    """
    _require(isinstance(bundle, dict), "bundle must be an object")
    case_id = bundle.get("case_id")
    if not isinstance(case_id, str) or not case_id.strip():
        case_id = next((layer.get("case_id") for layer in _metadata_layers(snapshot_case)
                        if isinstance(layer.get("case_id"), str) and layer["case_id"].strip()), None)
    _text(case_id, "case_id")
    _require(split in ALLOWED_TARGET_SPLITS, "split must be test, development, or calibration")
    if project_id is not None:
        _text(project_id, "project_id")
        stable_project = f"explicit:{_slug(project_id)}"
    else:
        stable_project = _derive_project_id(snapshot_case)

    source_sha256: set[str] = set()
    source_fingerprints: set[str] = set()
    for source in _source_rows(bundle, snapshot_case):
        _require(isinstance(source, dict), "source entries must be objects")
        source_text = source.get("text")
        recorded_sha = source.get("sha256")
        if isinstance(source_text, str):
            actual_sha = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
            if recorded_sha is not None:
                _require(recorded_sha == actual_sha, "Source SHA-256 does not match frozen source text")
            source_sha256.add(actual_sha)
            source_fingerprints.add(normalized_solidity_fingerprint(source_text))
        elif recorded_sha is not None:
            source_sha256.add(_sha(recorded_sha, "source sha256"))
    return {
        "case_id": case_id,
        "project_id": stable_project,
        "split": split,
        "source_sha256": sorted(source_sha256),
        "source_fingerprints": sorted(source_fingerprints),
    }


def validate_examples(library: dict) -> dict:
    """Validate a v2 human-confirmed calibration-example library."""
    _keys(library, {"schema_version", "version", "examples"})
    _require(library["schema_version"] == 2, "Calibration examples must use schema_version 2")
    _text(library["version"], "calibration version")
    examples = _list(library["examples"], "examples")
    ids: set[str] = set()
    for example in examples:
        _keys(example, {"id", "rubric", "report_text", "reference_text", "decision", "explanation",
                        "reviewer", "source_evidence", "review_result_sha256", "origin"})
        _text(example["id"], "example id")
        _require(example["id"] not in ids, "Duplicate example id")
        ids.add(example["id"])
        _require(example["rubric"] in {"strict", "lenient"}, "Invalid example rubric")
        for field in ("report_text", "reference_text", "explanation", "reviewer"):
            _text(example[field], field)
        _require(example["decision"] in {"matched", "not_matched"},
                 "Only resolved human matching judgments are calibration examples")
        _sha(example["review_result_sha256"], "review_result_sha256")
        evidence = _list(example["source_evidence"], "source_evidence")
        _require(bool(evidence), "Calibration example needs human-reviewed source evidence")
        for item in evidence:
            _validate_source_evidence_item(item)
        origin = example["origin"]
        _keys(origin, {"case_id", "project_id", "split", "source_sha256", "source_fingerprints"})
        _text(origin["case_id"], "origin.case_id")
        _text(origin["project_id"], "origin.project_id")
        _require(origin["split"] == "calibration", "Calibration examples must come from calibration split")
        for field in ("source_sha256", "source_fingerprints"):
            values = _list(origin[field], f"origin.{field}")
            _require(bool(values), f"origin.{field} cannot be empty")
            for value in values:
                _sha(value, f"origin.{field} entry")
            _require(len(values) == len(set(values)), f"Duplicate value in origin.{field}")
    return library


def _validate_identity(identity: dict, require_sources: bool = True) -> dict:
    _keys(identity, {"case_id", "project_id", "split", "source_sha256", "source_fingerprints"})
    _text(identity["case_id"], "identity.case_id")
    _require(identity["split"] in ALLOWED_TARGET_SPLITS, "Invalid target split")
    if identity["project_id"] is not None:
        _text(identity["project_id"], "identity.project_id")
    for field in ("source_sha256", "source_fingerprints"):
        values = _list(identity[field], f"identity.{field}")
        for value in values:
            _sha(value, f"identity.{field} entry")
        _require(len(values) == len(set(values)), f"Duplicate value in identity.{field}")
        if require_sources:
            _require(bool(values), f"Nonempty calibration library requires target {field}")
    return identity


def validate_examples_for_identity(library: dict, identity: dict) -> dict:
    """Reject calibration examples sharing case, project, or source with target."""
    validate_examples(library)
    examples = library["examples"]
    if not examples:
        return library
    _validate_identity(identity)
    _require(identity["project_id"] is not None,
             "Cannot use nonempty calibration examples without a stable project_id; provide --project-id")
    for example in examples:
        origin = example["origin"]
        _require(origin["case_id"] != identity["case_id"],
                 "Calibration example and target are from the same case")
        _require(origin["project_id"] != identity["project_id"],
                 "Calibration example and target are from the same project")
        _require(not (set(origin["source_sha256"]) & set(identity["source_sha256"])),
                 "Calibration example and target share an identical source file")
        _require(not (set(origin["source_fingerprints"]) & set(identity["source_fingerprints"])),
                 "Calibration example and target share a normalized Solidity source")
    return library


def _validate_source_evidence_item(evidence: dict) -> None:
    _keys(evidence, {"source_path", "start_line", "end_line", "quote"})
    _text(evidence["source_path"], "source_evidence.source_path")
    start, end = evidence["start_line"], evidence["end_line"]
    _require(type(start) is int and type(end) is int and 1 <= start <= end,
             "Invalid source evidence line range")
    _text(evidence["quote"], "source_evidence.quote")


def _validate_source_evidence(evidence: list, sources: list[dict]) -> None:
    _list(evidence, "source_evidence")
    source_map = {source["path"]: source["text"].splitlines()
                  for source in sources if isinstance(source, dict)
                  and isinstance(source.get("path"), str) and isinstance(source.get("text"), str)}
    for item in evidence:
        _validate_source_evidence_item(item)
        _require(item["source_path"] in source_map, "Source evidence is outside frozen source snapshot")
        lines = source_map[item["source_path"]]
        _require(item["end_line"] <= len(lines), "Source evidence line range exceeds source")
        _require(item["quote"] in "\n".join(lines[item["start_line"] - 1:item["end_line"]]),
                 "Source evidence quote does not occur at the cited original lines")


def export_examples(result: dict, result_sha: str, base: dict, version: str) -> dict:
    """Export only explicit human-resolved v6 match reviews from calibration data."""
    validate_examples(base)
    _require(result.get("protocol_id") == "actaint-evaluation-v6",
             "Calibration export requires a v6 result")
    _text(version, "version")
    _require(version != base["version"], "Calibration updates require a new library version")
    _sha(result_sha, "result_sha")
    identity = result.get("identity")
    _require(isinstance(identity, dict), "Result is missing v6 evaluation identity")
    _validate_identity(identity)
    _require(identity["split"] == "calibration",
             "Only separately assigned calibration cases may be exported; test results cannot be relabeled")
    context = result.get("matching_context")
    _require(isinstance(context, dict), "Result is missing frozen matching_context")
    _require(bool(result.get("matching_review_history")),
             "Examples require explicit human matching review history")
    _require(isinstance(context.get("report_blocks"), list)
             and isinstance(context.get("references"), list)
             and isinstance(context.get("sources"), list), "Incomplete matching_context")
    blocks = {block["id"]: block for block in context["report_blocks"]}
    references = {ref["id"]: ref for ref in context["references"]}
    library = deepcopy(base)
    library["version"] = version
    existing = {example["id"] for example in library["examples"]}
    latest: dict[tuple[str, str], tuple[str, dict]] = {}
    for review in result["matching_review_history"]:
        _require(isinstance(review, dict), "Invalid matching review history")
        if review.get("review_type") != "human":
            continue
        reviewer = _text(review.get("reviewer"), "human reviewer")
        decisions = _list(review.get("decisions"), "matching review decisions")
        for row in decisions:
            _require(isinstance(row, dict), "Invalid human matching decision")
            rubric, reference_id = row.get("rubric"), row.get("reference_id")
            _require(rubric in {"strict", "lenient"}, "Invalid human review rubric")
            _require(reference_id in references, "Human review references unknown frozen GT")
            _require(row.get("decision") in {"matched", "not_matched", "unresolved"},
                     "Invalid human matching decision")
            latest[rubric, reference_id] = (reviewer, row)

    added = 0
    for (rubric, reference_id), (reviewer, row) in latest.items():
        # The latest explicit human decision wins even when it is unresolved or
        # flags a GT issue. Never resurrect an older resolved judgment.
        if row["decision"] not in {"matched", "not_matched"} or row.get("category") == "gt_issue":
            continue
        _text(row.get("reason"), "human review reason")
        evidence = row.get("source_evidence")
        _require(isinstance(evidence, list) and bool(evidence),
                 "Resolved human review requires source evidence")
        _validate_source_evidence(evidence, context["sources"])
        report_evidence = _list(row.get("report_evidence"), "human report evidence")
        cited_blocks: set[str] = set()
        for cited in report_evidence:
            _keys(cited, {"block_id", "quote"})
            _require(cited["block_id"] in blocks, "Human review cites unknown frozen report block")
            _text(cited["quote"], "human report quote")
            _require(cited["quote"] in blocks[cited["block_id"]].get("text", ""),
                     "Human report quote does not occur verbatim in frozen report")
            cited_blocks.add(cited["block_id"])
        if row["decision"] == "matched":
            _require(bool(report_evidence), "Matched calibration example needs report evidence")
        else:
            _require(not report_evidence, "A not_matched calibration review cannot claim report evidence")
        identifier = "E-" + hashlib.sha256(
            json.dumps([result_sha, rubric, reference_id], separators=(",", ":")).encode()
        ).hexdigest()[:16]
        if identifier in existing:
            continue
        report_text = "\n\n".join(blocks[block_id]["text"] for block_id in sorted(cited_blocks))
        if not report_text:
            report_text = "\n\n".join(block["text"] for block in context["report_blocks"])
        reference = references[reference_id]
        reference_text = reference.get("description") or reference.get("summary")
        _text(reference_text, "frozen reference description")
        library["examples"].append({
            "id": identifier,
            "rubric": rubric,
            "report_text": report_text,
            "reference_text": reference_text,
            "decision": row["decision"],
            "explanation": row["reason"],
            "reviewer": reviewer,
            "source_evidence": deepcopy(evidence),
            "review_result_sha256": result_sha,
            "origin": deepcopy(identity),
        })
        existing.add(identifier)
        added += 1
    _require(added > 0, "No new eligible human-resolved matching judgments to export")
    return validate_examples(library)


def _validated_evidence_documents(document: dict, base_dir: str | Path | None) -> dict[str, str]:
    docs = _list(document["evidence_documents"], "evidence_documents")
    texts: dict[str, str] = {}
    for evidence_doc in docs:
        _keys(evidence_doc, {"id", "sha256", "text"}, {"path"})
        identifier = _text(evidence_doc["id"], "evidence document id")
        _require(identifier not in texts, "Duplicate evidence document id")
        digest = _sha(evidence_doc["sha256"], "evidence document sha256")
        report_text = _text(evidence_doc["text"], "evidence document text")
        _require(hashlib.sha256(report_text.encode("utf-8")).hexdigest() == digest,
                 "Evidence document SHA-256 does not match its frozen text")
        path_value = evidence_doc.get("path")
        if path_value is not None:
            _text(path_value, "evidence document path")
            if base_dir is not None:
                root = Path(base_dir).resolve()
                path = (root / path_value).resolve()
                _require(root == path or root in path.parents,
                         "Evidence document path escapes --base-dir")
                _require(path.is_file(), "Frozen original vulnerability report does not exist")
                raw = path.read_bytes()
                _require(hashlib.sha256(raw).hexdigest() == digest,
                         "Original vulnerability report file SHA-256 does not match")
                try:
                    on_disk = raw.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise ValueError("Original vulnerability report must be UTF-8") from exc
                _require(on_disk == report_text,
                         "Evidence document text differs from the frozen original report file")
        texts[identifier] = report_text
    return texts


def validate_reference_cards(document: dict, bundle: dict, base_dir: str | Path | None = None) -> dict:
    """Validate explicitly attributed reference cards against frozen evidence.

    Draft templates intentionally fail this validator and therefore cannot be
    attached to a matching bundle.
    """
    _keys(document, {"schema_version", "version", "evidence_documents", "cards"})
    _require(document["schema_version"] == 1, "Reference cards must use schema_version 1")
    _text(document["version"], "reference-card version")
    cards = _list(document["cards"], "cards")
    _require(isinstance(bundle, dict), "bundle must be an object")
    refs = {ref["id"]: ref for ref in bundle.get("references", [])}
    _require(bool(refs), "Bundle has no frozen references")
    seen: set[str] = set()
    report_texts = _validated_evidence_documents(document, base_dir)
    required = {"reference_id", "case_id", "status", "review_type", "reviewer", "authorization_boundary", "sensitive_effect",
                "root_cause", "related_paths", "preconditions", "fix_boundary", "source_evidence",
                "report_evidence"}
    for card in cards:
        _keys(card, required)
        reference_id = _text(card["reference_id"], "card.reference_id")
        _require(reference_id in refs, "Reference card cites unknown frozen reference")
        _require(reference_id not in seen, "Duplicate reference card")
        seen.add(reference_id)
        _require(card["case_id"] == bundle.get("case_id"), "Reference card belongs to another case")
        _require(card["status"] == "reviewed", "Only reviewed reference cards may be attached")
        _require(card["review_type"] in {"human", "agent_source_review"}, "Invalid reference-card review_type")
        _text(card["reviewer"], "human reviewer")
        for field in ("authorization_boundary", "sensitive_effect", "root_cause", "fix_boundary"):
            _text(card[field], f"card.{field}")
        for field in ("related_paths", "preconditions"):
            values = _list(card[field], f"card.{field}")
            for value in values:
                _text(value, f"card.{field} entry")
        source_evidence = _list(card["source_evidence"], "card.source_evidence")
        _require(bool(source_evidence), "Reference card requires source evidence")
        _validate_source_evidence(source_evidence, bundle.get("sources", []))
        report_evidence = _list(card["report_evidence"], "card.report_evidence")
        _require(bool(report_evidence), "Reference card requires frozen report evidence")
        for item in report_evidence:
            _keys(item, {"document_id", "quote"})
            _require(item["document_id"] in report_texts,
                     "Reference-card evidence must cite an independent original vulnerability report")
            _text(item["quote"], "card.report_evidence.quote")
            _require(item["quote"] in report_texts[item["document_id"]],
                     "Reference report quote does not occur in frozen original report")
    return document


def reference_card_template(bundle: dict) -> dict:
    """Return an explicitly marked draft; it cannot pass validation or be attached."""
    cards = []
    for reference in bundle.get("references", []):
        cards.append({
            "reference_id": reference.get("id", ""),
            "case_id": bundle.get("case_id", ""),
            "reviewer": "",
            "authorization_boundary": "",
            "sensitive_effect": "",
            "root_cause": "",
            "related_paths": [],
            "preconditions": [],
            "fix_boundary": "",
            "source_evidence": [],
            "report_evidence": [],
        })
    return {"schema_version": 1, "version": "draft", "status": "draft_not_for_matching",
            "evidence_documents": [], "cards": cards}


def attach_reference_cards(bundle: dict, document: dict | None,
                           base_dir: str | Path | None = None) -> dict:
    """Attach validated cards on the evaluation side, or mark summary-only quality."""
    attached = deepcopy(bundle)
    if document is None:
        attached["reference_quality"] = {
            "quality": "summary_only",
            "version": None,
            "reason": "No structured reference cards were supplied; frozen summary/reason retained.",
            "per_reference": {reference["id"]: "summary_only"
                               for reference in attached.get("references", [])},
        }
        attached["reference_cards"] = []
        return attached
    validate_reference_cards(document, attached, base_dir=base_dir)
    cards = {card["reference_id"]: deepcopy(card) for card in document["cards"]}
    for reference in attached.get("references", []):
        if reference["id"] in cards:
            reference["structured_context"] = cards[reference["id"]]
    per_reference = {
        reference["id"]: ("structured_reference_card_v1" if reference["id"] in cards else "summary_only")
        for reference in attached.get("references", [])
    }
    all_references_covered = bool(per_reference) and all(
        value == "structured_reference_card_v1" for value in per_reference.values())
    attached["reference_cards"] = deepcopy(document["cards"])
    attached["reference_quality"] = {
        "quality": "structured_reference_card_v1" if all_references_covered else "partial_reference_cards_v1",
        "version": document["version"],
        "reference_ids": sorted(cards),
        "review_types": {card["reference_id"]: card["review_type"] for card in document["cards"]},
        "per_reference": per_reference,
    }
    return attached

