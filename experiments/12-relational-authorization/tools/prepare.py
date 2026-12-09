#!/usr/bin/env python3
"""Prepare content-addressed, source-only inputs for experiment 12.

The builder reads only the frozen dataset manifest and registered Solidity
bytes. Evaluation references, descriptions, reports and fixed sources are not
opened. The emitted sample IDs are neutral and do not contain case identities.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Any


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
EXPERIMENT_MANIFEST = HERE / "manifest.json"
DATASET_MANIFEST = ROOT / "datasets" / "manifest.json"
INPUTS = HERE / "inputs"


class PreparationError(ValueError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def write_frozen(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise PreparationError(f"frozen artifact differs: {path}")
        return
    path.write_bytes(data)


def _mask_noncode(source: str) -> str:
    """Mask comments and string contents while preserving offsets/newlines."""
    chars = list(source)
    i = 0
    state = "code"
    quote = ""
    while i < len(chars):
        c = chars[i]
        n = chars[i + 1] if i + 1 < len(chars) else ""
        if state == "code":
            if c == "/" and n == "/":
                chars[i] = chars[i + 1] = " "
                state = "line"
                i += 2
                continue
            if c == "/" and n == "*":
                chars[i] = chars[i + 1] = " "
                state = "block"
                i += 2
                continue
            if c in {'"', "'"}:
                quote = c
                chars[i] = " "
                state = "string"
                i += 1
                continue
        elif state == "line":
            if c == "\n":
                state = "code"
            else:
                chars[i] = " "
        elif state == "block":
            if c == "*" and n == "/":
                chars[i] = chars[i + 1] = " "
                state = "code"
                i += 2
                continue
            if c != "\n":
                chars[i] = " "
        else:
            if c == "\\":
                chars[i] = " "
                if i + 1 < len(chars) and chars[i + 1] != "\n":
                    chars[i + 1] = " "
                i += 2
                continue
            if c == quote:
                chars[i] = " "
                state = "code"
            elif c != "\n":
                chars[i] = " "
        i += 1
    return "".join(chars)


def _line(source: str, offset: int) -> int:
    return source.count("\n", 0, offset) + 1


def _matching_brace(masked: str, opening: int) -> int:
    depth = 0
    for index in range(opening, len(masked)):
        if masked[index] == "{":
            depth += 1
        elif masked[index] == "}":
            depth -= 1
            if depth == 0:
                return index
    raise PreparationError(f"unmatched Solidity brace at byte/character offset {opening}")


DECLARATION_RE = re.compile(
    r"\b(?P<kind>contract|library|interface)\s+(?P<name>[A-Za-z_$][\w$]*)[^;{]*\{",
    re.MULTILINE,
)
CALLABLE_RE = re.compile(
    r"\b(?:(?P<function>function)\s*(?P<fname>[A-Za-z_$][\w$]*)?"
    r"|(?P<constructor>constructor)|(?P<receive>receive)|(?P<fallback>fallback)"
    r"|(?P<modifier>modifier)\s+(?P<mname>[A-Za-z_$][\w$]*))"
    r"\s*\((?P<params>.*?)\)\s*(?P<tail>[^;{]*)(?P<end>[;{])",
    re.DOTALL,
)
VISIBILITY_RE = re.compile(r"\b(public|external|internal|private)\b")
MEMBER_CALL_RE = re.compile(r"\.\s*([A-Za-z_$][\w$]*)\s*(?:\{|\()")
SIGNALS = {
    "msg_sender": re.compile(r"\bmsg\s*\.\s*sender\b"),
    "tx_origin": re.compile(r"\btx\s*\.\s*origin\b"),
    "owner_of": re.compile(r"\bownerOf\s*\("),
    "get_approved": re.compile(r"\bgetApproved\s*\("),
    "approval_for_all": re.compile(r"\bisApprovedForAll\s*\("),
    "transfer_from": re.compile(r"\b(?:safe)?transferFrom\s*\("),
    "transfer": re.compile(r"\.\s*(?:safe)?transfer\s*\("),
    "approve": re.compile(r"\.\s*(?:safe)?approve\s*\("),
    "low_level_call": re.compile(r"\.\s*(?:call|delegatecall|staticcall)\b"),
    "create2": re.compile(r"\bcreate2\b"),
    "contract_creation": re.compile(r"\bnew\s+[A-Za-z_$][\w$]*"),
    "require_or_assert": re.compile(r"\b(?:require|assert)\s*\("),
    "state_like_write": re.compile(r"\b[A-Za-z_$][\w$]*(?:\s*\[[^;\n]+?\])+\s*(?:=|\+=|-=|\+\+|--)")
}


def source_outline(source: str, display_name: str) -> dict[str, Any]:
    masked = _mask_noncode(source)
    contracts: list[dict[str, Any]] = []
    for match in DECLARATION_RE.finditer(masked):
        opening = masked.find("{", match.start(), match.end())
        closing = _matching_brace(masked, opening)
        contracts.append({
            "kind": match.group("kind"),
            "name": match.group("name"),
            "start": match.start(),
            "end": closing,
            "start_line": _line(source, match.start()),
            "end_line": _line(source, closing),
        })

    callables: list[dict[str, Any]] = []
    for match in CALLABLE_RE.finditer(masked):
        owner = next((item for item in reversed(contracts)
                      if item["start"] <= match.start() <= item["end"]), None)
        if match.group("function"):
            kind = "function"
            name = match.group("fname") or "fallback"
        elif match.group("modifier"):
            kind = "modifier"
            name = match.group("mname")
        elif match.group("constructor"):
            kind, name = "constructor", "constructor"
        elif match.group("receive"):
            kind, name = "receive", "receive"
        else:
            kind, name = "fallback", "fallback"
        opening = masked.find("{", match.start(), match.end())
        if match.group("end") == ";":
            closing = match.end() - 1
            body = ""
        else:
            closing = _matching_brace(masked, opening)
            body = source[opening:closing + 1]
        tail = " ".join(match.group("tail").split())
        visibility_match = VISIBILITY_RE.search(tail)
        visibility = visibility_match.group(1) if visibility_match else (
            "internal" if kind == "function" else "n/a"
        )
        found_signals = sorted(name for name, pattern in SIGNALS.items() if pattern.search(body))
        calls = sorted(set(MEMBER_CALL_RE.findall(body)))
        externally_reachable = kind in {"constructor", "receive", "fallback"} or visibility in {"public", "external"}
        if externally_reachable or found_signals or kind == "modifier":
            callables.append({
                "contract": owner["name"] if owner else None,
                "kind": kind,
                "name": name,
                "visibility": visibility,
                "header_tail": tail,
                "start_line": _line(source, match.start()),
                "end_line": _line(source, closing),
                "externally_reachable": externally_reachable,
                "signals": found_signals,
                "member_calls": calls,
            })
    return {
        "file": display_name,
        "contracts": [{key: item[key] for key in ("kind", "name", "start_line", "end_line")}
                      for item in contracts],
        "callables": callables,
    }


def _validate_scope(source: dict[str, Any], content: bytes) -> dict[str, Any] | None:
    scope = source.get("target_scope")
    if scope is None:
        return None
    if scope.get("schema_version") != 1 or scope.get("source_sha256") != source.get("sha256"):
        raise PreparationError(f"invalid target_scope binding for {source.get('path')}")
    lines = content.splitlines(keepends=True)
    for section in scope.get("dependency_only_sections", []):
        start, end = section.get("start_line"), section.get("end_line")
        if not isinstance(start, int) or not isinstance(end, int) or start < 1 or end < start or end > len(lines):
            raise PreparationError(f"invalid dependency-only bounds for {source.get('path')}")
        actual = sha256(b"".join(lines[start - 1:end]))
        if actual != section.get("sha256"):
            raise PreparationError(f"dependency-only section hash mismatch: {section.get('original_path')}")
    return scope


def _display_name(source: dict[str, Any]) -> str:
    value = source["path"]
    marker = "/buggy/"
    return value.split(marker, 1)[1] if marker in value else Path(value).name


def prepare(root: Path = ROOT, here: Path = HERE) -> dict[str, Any]:
    experiment = json.loads((here / "manifest.json").read_text(encoding="utf-8"))
    dataset_path = root / experiment["dataset"]["manifest_path"]
    dataset_bytes = dataset_path.read_bytes()
    if sha256(dataset_bytes) != experiment["dataset"]["manifest_sha256"]:
        raise PreparationError("dataset manifest differs from frozen experiment snapshot")
    dataset = json.loads(dataset_bytes)
    if dataset.get("registry_version") != experiment["dataset"]["registry_version"]:
        raise PreparationError("dataset registry version mismatch")
    cases = {case["case_id"]: case for case in dataset["cases"]}

    prepared_groups = []
    for group in experiment["groups"]:
        sample_id = group["sample_id"]
        unique: dict[str, dict[str, Any]] = {}
        for case_id in group["case_ids"]:
            case = cases.get(case_id)
            if not case or case.get("status") != "classified":
                raise PreparationError(f"selected case not classified/present: {case_id}")
            for source in case.get("source_files", []):
                path = (root / source["path"]).resolve()
                allowed = (root / "datasets" / "test_cases").resolve()
                try:
                    path.relative_to(allowed)
                except ValueError as exc:
                    raise PreparationError(f"source outside test_cases: {source['path']}") from exc
                content = path.read_bytes()
                if sha256(content) != source.get("sha256"):
                    raise PreparationError(f"source hash mismatch: {source['path']}")
                if len(content.decode("utf-8").splitlines()) != source.get("line_count"):
                    raise PreparationError(f"source line count mismatch: {source['path']}")
                scope = _validate_scope(source, content)
                prior = unique.get(source["sha256"])
                item = {
                    "display_name": _display_name(source),
                    "registered_path": source["path"],
                    "sha256": source["sha256"],
                    "line_count": source["line_count"],
                    "target_scope": scope,
                    "content": content,
                }
                if prior is not None:
                    if prior["content"] != content or prior["target_scope"] != scope:
                        raise PreparationError(f"inconsistent duplicate source: {source['sha256']}")
                    continue
                unique[source["sha256"]] = item

        names: dict[str, int] = {}
        for item in unique.values():
            names[item["display_name"]] = names.get(item["display_name"], 0) + 1
        sources = []
        outlines = []
        for index, item in enumerate(unique.values(), 1):
            display = item["display_name"]
            if names[display] > 1:
                display = f"source-{index:02d}/{display}"
            text = item["content"].decode("utf-8")
            outline = source_outline(text, display)
            outlines.append(outline)
            sources.append({key: item[key] for key in (
                "registered_path", "sha256", "line_count", "target_scope"
            )} | {"display_name": display})

        scope_summary = []
        for source in sources:
            dependency = (source["target_scope"] or {}).get("dependency_only_sections", [])
            scope_summary.append({
                "file": source["display_name"],
                "role": "target_with_dependency_only_sections" if dependency else "audit_target",
                "dependency_only_sections": dependency,
            })
        header = {
            "sample_id": sample_id,
            "scope": scope_summary,
            "source_outline": outlines,
            "notice": "The outline is deterministic navigation metadata. Solidity source below is authoritative. Dependency-only sections are context, not independent audit targets."
        }
        parts = [
            "BEGIN NEUTRAL SMART-CONTRACT SAMPLE\n",
            json.dumps(header, ensure_ascii=False, separators=(",", ":")),
            "\nEND SAMPLE METADATA\n",
        ]
        for source in sources:
            item = unique[source["sha256"]]
            parts.extend([
                f"\nBEGIN SOLIDITY SOURCE {source['display_name']} SHA256 {source['sha256']}\n",
                item["content"].decode("utf-8"),
                "\nEND SOLIDITY SOURCE\n",
            ])
        bundle = "".join(parts).encode()
        sample_dir = here / "inputs" / sample_id
        write_frozen(sample_dir / "bundle.txt", bundle)
        write_frozen(sample_dir / "scope.json", json_bytes({
            "schema_version": 1,
            "sample_id": sample_id,
            "sources": sources,
            "bundle_sha256": sha256(bundle),
        }))
        prepared_groups.append({
            "sample_id": sample_id,
            "case_count": len(group["case_ids"]),
            "source_count_registered": sum(len(cases[cid].get("source_files", [])) for cid in group["case_ids"]),
            "source_count_unique": len(sources),
            "canonical_gt_count": group["canonical_gt_count"],
            "bundle_path": str((sample_dir / "bundle.txt").relative_to(root)),
            "bundle_sha256": sha256(bundle),
            "scope_path": str((sample_dir / "scope.json").relative_to(root)),
            "sources": sources,
        })

    index = {
        "schema_version": 1,
        "builder_version": experiment["input"]["builder_version"],
        "dataset_manifest_sha256": sha256(dataset_bytes),
        "sample_count": len(prepared_groups),
        "registered_case_count": sum(len(group["case_ids"]) for group in experiment["groups"]),
        "canonical_gt_count": sum(group["canonical_gt_count"] for group in experiment["groups"]),
        "groups": prepared_groups,
    }
    write_frozen(here / "inputs" / "index.json", json_bytes(index))
    return index


def main() -> int:
    index = prepare()
    print(json.dumps({
        "prepared": index["sample_count"],
        "registered_cases": index["registered_case_count"],
        "canonical_gt": index["canonical_gt_count"],
        "index": str((HERE / "inputs" / "index.json").relative_to(ROOT)),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

