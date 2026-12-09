"""Post-hoc, source-anchored evaluation of experiment-71 staging output.

This evaluator does not add or repair candidate paths. It matches only the
frozen entry identity, source hash, and call-site witness already present in
the staging JSON. Ordinal 056 is reported separately because it needs a
cross-source connected path that the ordinary per-unit candidate schema may
not represent.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from typing import Any


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PARSER_ROOT = ROOT / "experiments/69-token-debit-census"
if str(PARSER_ROOT) not in sys.path:
    sys.path.insert(0, str(PARSER_ROOT))
from solidity import parse as parse_solidity  # type: ignore[import-not-found]


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _source(path: str) -> bytes:
    return (ROOT / path).read_bytes()


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _line(raw: bytes, number: int) -> str:
    lines = raw.decode("utf-8").splitlines()
    if number < 1 or number > len(lines):
        return ""
    return lines[number - 1]


def _audit_oracle(oracle: dict[str, Any]) -> list[dict[str, Any]]:
    """Verify every cited source hash and referenced entry/call line exists."""
    audit: list[dict[str, Any]] = []
    groups = [("direct_gt", oracle["direct_gt"]), ("composite_gt", [oracle["composite_gt"]]),
              ("controls", oracle["controls"])]
    for group, rows in groups:
        for item in rows:
            sources: list[tuple[str, dict[str, Any]]] = []
            entry_source = item.get("entry", {}).get("source")
            if entry_source:
                sources.append(("entry", entry_source))
            witness = item.get("witness", {})
            call_source = witness.get("call_source")
            if isinstance(call_source, dict):
                # Usually the same file as entry; retain a second check because
                # wrapper witnesses may point elsewhere.
                sources.append(("witness", call_source))
            elif isinstance(call_source, int) and entry_source:
                sources.append(("witness", {"path": entry_source["path"], "line": call_source}))
            for frame in item.get("required_call_trace", []):
                frame_source = frame.get("source")
                if frame_source:
                    sources.append((f"frame-{frame['frame']}", frame_source))
            seen: set[tuple[str, str]] = set()
            for kind, ref in sources:
                path = ref.get("path")
                if not path or (kind, path) in seen:
                    continue
                seen.add((kind, path))
                raw = _source(path)
                actual = _sha(raw)
                expected = ref.get("sha256")
                start = ref.get("definition_line", ref.get("start_line", ref.get("line")))
                end = ref.get("end_line", start)
                line_ok = bool(start and end and _line(raw, int(start)) and _line(raw, int(end)))
                call_text = witness.get("statement") if kind == "witness" else None
                call_line = int(ref["line"]) if kind == "witness" and ref.get("line") else None
                if call_text and call_line:
                    nearby = "".join(_line(raw, n) for n in range(max(1, call_line - 3), call_line + 4))
                    normalize = lambda value: "".join(value.split())
                    parts = [part for part in call_text.split("...") if part]
                    normalized_nearby = normalize(nearby)
                    statement_ok = all(normalize(part) in normalized_nearby for part in parts)
                else:
                    statement_ok = True
                audit.append({
                    "group": group, "id": item["id"], "reference": kind,
                    "path": path, "sha256_expected": expected,
                    "sha256_actual": actual, "sha256_ok": expected in (None, actual),
                    "line_range": [start, end], "line_range_ok": line_ok,
                    "statement_ok": statement_ok,
                })
            if entry_source:
                source_raw = _source(entry_source["path"])
                parsed = parse_solidity(source_raw.decode("utf-8"))
                parsed_functions = [
                    (declaration["name"], function)
                    for declaration in parsed["contracts"]
                    for function in declaration["functions"]
                    if function["start_line"] == entry_source["definition_line"]
                ]
                expected_declaration = item.get("entry", {}).get("declaration", item.get("declaration"))
                expected_signature = item["entry"].get("signature")
                parser_match = any(
                    declaration_name == expected_declaration
                    and function["signature"] == expected_signature
                    and function["end_line"] == entry_source["end_line"]
                    for declaration_name, function in parsed_functions
                )
                audit.append({
                    "group": group, "id": item["id"], "reference": "frozen_parser_entry",
                    "path": entry_source["path"], "sha256_actual": _sha(source_raw),
                    "sha256_expected": entry_source.get("sha256"),
                    "sha256_ok": entry_source.get("sha256") in (None, _sha(source_raw)),
                    "parsed_candidates": [
                        {"declaration": name, "signature": fn["signature"], "end_line": fn["end_line"]}
                        for name, fn in parsed_functions
                    ],
                    "entry_parser_match": parser_match,
                    "line_range_ok": parser_match, "statement_ok": True,
                })
    return audit


def _variant_matches(item: dict[str, Any], variant: dict[str, Any]) -> bool:
    source = item["entry"]["source"]
    entry = variant.get("entry", {})
    expected_declaration = item.get("entry", {}).get("declaration", item.get("declaration"))
    return (
        variant.get("source_sha256") == source.get("sha256")
        and variant.get("declaration") == expected_declaration
        and variant.get("signature") == item["entry"].get("signature")
        and entry.get("start_line") == source.get("definition_line")
        and entry.get("end_line") == source.get("end_line")
        and source.get("path") in variant.get("paths", [])
    )


def _evaluate_entry(item: dict[str, Any], candidates: list[dict[str, Any]]) -> dict[str, Any]:
    exact_variants = [
        (candidate, variant)
        for candidate in candidates
        for variant in candidate.get("variants", [])
        if _variant_matches(item, variant)
    ]
    witness = item.get("witness", {})
    expected_line = (witness.get("call_source") or {}).get("line")
    paths = [
        (candidate, variant, forwarding)
        for candidate, variant in exact_variants
        for forwarding in variant.get("forwarding_paths", [])
        if forwarding.get("call", {}).get("line") == expected_line
        and forwarding.get("selector", {}).get("controlled") is True
        and any(
            source.get("index") == item.get("selector_parameter_index")
            for source in forwarding.get("selector", {}).get("source_parameters", [])
        )
    ]
    anchor = item.get("business_branch_anchor", {}).get("line")
    branch_paths = [
        (candidate, variant, forwarding)
        for candidate, variant, forwarding in paths
        if anchor is not None and any(frame.get("line") == anchor for frame in forwarding.get("call_path", []))
    ]
    return {
        "id": item["id"], "ordinal": item.get("ordinal"),
        "project": item.get("project"),
        "entry_identity_matched": bool(exact_variants),
        "exact_controlled_call_witness_matched": bool(paths),
        "registered_business_branch_matched": bool(branch_paths),
        "registered_branch_anchor": anchor,
        "matching_candidate_keys": sorted({candidate["candidate_key"] for candidate, _ in exact_variants}),
        "matching_call_lines": sorted({forwarding.get("call", {}).get("line") for _, _, forwarding in paths}),
        "selector_sources": [forwarding.get("selector", {}).get("source_parameters", []) for _, _, forwarding in paths],
        "calldata_sources": [forwarding.get("selector", {}).get("data_parameters", []) for _, _, forwarding in paths],
        "target_sources": [forwarding.get("target_sources", []) for _, _, forwarding in paths],
        "call_paths": [forwarding.get("call_path", []) for _, _, forwarding in paths],
        "call_path_source_identity": [
            {"path": item["entry"]["source"]["path"], "sha256": item["entry"]["source"]["sha256"]}
            for _ in paths
        ],
    }


def _evaluate_control(item: dict[str, Any], candidates: list[dict[str, Any]]) -> dict[str, Any]:
    source = item["entry"]["source"]
    call_source = item.get("witness", {}).get("call_source")
    call_line = call_source.get("line") if isinstance(call_source, dict) else call_source
    exact_variants = [
        (candidate, variant)
        for candidate in candidates
        for variant in candidate.get("variants", [])
        if _variant_matches(item, variant)
    ]
    call_paths = [
        (candidate, variant, forwarding)
        for candidate, variant in exact_variants
        for forwarding in variant.get("forwarding_paths", [])
        if forwarding.get("call", {}).get("line") == call_line
    ]
    return {
        "id": item["id"], "project": item.get("project"), "status": item.get("status"),
        "entry_identity_matched": bool(exact_variants),
        "exact_callsite_present_in_staging": bool(call_paths),
        "controlled_selector_path_present": any(
            forwarding.get("selector", {}).get("controlled") is True
            for _, _, forwarding in call_paths
        ),
        "call_line": call_line,
        "candidate_keys": sorted({candidate["candidate_key"] for candidate, _, _ in call_paths}),
        "call_paths": [forwarding.get("call_path", []) for _, _, forwarding in call_paths],
    }


def _evaluate_composite(item: dict[str, Any], candidates: list[dict[str, Any]]) -> dict[str, Any]:
    """Require one staged forwarding path to retain all three connected frames."""
    entry = item["entry"]
    entry_present = any(
        _variant_matches(item, variant)
        for candidate in candidates for variant in candidate.get("variants", [])
    )
    required = item["required_call_trace"]
    final_source = required[2]["source"]
    final_line = required[2]["selector_callsite"]
    # A composite match is deliberately strict: a single path must identify
    # the Controller entry frame, delegatecall frame, and converter CALL frame.
    connected: list[dict[str, Any]] = []
    final_seen = False
    delegatecall_seen = False
    controller_entry_seen = entry_present
    for candidate in candidates:
        for variant in candidate.get("variants", []):
            for forwarding in variant.get("forwarding_paths", []):
                call = forwarding.get("call", {})
                frames = forwarding.get("call_path", [])
                frame_keys = [(frame.get("declaration"), frame.get("function"), frame.get("line")) for frame in frames]
                if variant.get("source_sha256") == final_source.get("sha256") and final_source["path"] in variant.get("paths", []) and call.get("line") == final_line:
                    final_seen = True
                # The frozen staging format can prove connection only if it
                # explicitly carries both source-identified frames in order.
                controller_frame = any(
                    declaration == "ControllerV4" and function.startswith("swapExactJarForJar(")
                    for declaration, function, _ in frame_keys
                )
                converter_frame = any(
                    declaration == "CurveProxyLogic" and function.startswith("add_liquidity(")
                    for declaration, function, _ in frame_keys
                )
                delegatecall_frame = any(
                    declaration == "ControllerV4" and function.startswith("_execute(")
                    for declaration, function, _ in frame_keys
                )
                delegatecall_seen = delegatecall_seen or delegatecall_frame
                if controller_frame and delegatecall_frame and converter_frame and call.get("line") == final_line:
                    connected.append({"candidate_key": candidate["candidate_key"], "call_path": frames})
    return {
        "id": item["id"], "ordinal": item["ordinal"], "project": item["project"],
        "entry_identity_matched": entry_present,
        "controller_entry_present": controller_entry_seen,
        "delegatecall_frame_present_in_staging": delegatecall_seen,
        "converter_ordinary_call_candidate_found": final_seen,
        "connected_entry_delegatecall_final_call_path": bool(connected),
        "connected_paths": connected,
        "note": "A converter-only hit is not a composite GT hit; this field is true only when the staging path itself links the specified entry and converter frames.",
    }


def evaluate(staging: dict[str, Any], oracle: dict[str, Any]) -> dict[str, Any]:
    candidates = staging.get("all_candidates")
    if not isinstance(candidates, list):
        raise ValueError("staging JSON must contain all_candidates as a list")
    integrity = _audit_oracle(oracle)
    direct = [_evaluate_entry(item, candidates) for item in oracle["direct_gt"]]
    controls = [_evaluate_control(item, candidates) for item in oracle["controls"]]
    composite = _evaluate_composite(oracle["composite_gt"], candidates)
    manual_crosscheck = [
        {
            "id": "gt-018", "source_parameter_binding": "_swap arg[1] aggregatorData -> call calldata",
            "observed_order": ["BasePortfolioV2._swap line 540 ordinary CALL"],
            "crosscheck": "matches source; target is configured oneInchAggregatorAddress, not a caller target argument",
        },
        {
            "id": "gt-023", "source_parameter_binding": "swap arg[6] callData -> Address wrapper data; arg[2] target -> wrapper target",
            "registered_branch_order": ["swap ERC20 branch line 723", "Address.functionCall line 191-196", "Address.functionCallWithValue final CALL line 223"],
            "observed_staging_order": ["swap native branch line 709", "Address.functionCallWithValue final CALL line 223"],
            "crosscheck": "The staged route preserves the same controlled selector parameter and ordinary CALL, but follows the structurally equivalent native branch rather than the registered ERC20 branch anchor. It counts for entry+callee+selector coverage, not registered business-branch coverage.",
        },
        {
            "id": "gt-036", "source_parameter_binding": "transReward arg[0] data -> functionCall data -> functionCallWithValue data",
            "observed_order": ["token.transReward line 1406", "Address.functionCall line 1123", "Address.functionCallWithValue final CALL line 1172"],
            "crosscheck": "matches source and staging order; pool target is state-configured, not an entry parameter",
        },
        {
            "id": "gt-101", "source_parameter_binding": "payableCall arg[0] calls[]; each PayableCall has target, callData, value; callData supplies selector",
            "observed_order": ["VirtualAccount.payableCall line 1817 binds calls[i]", "ordinary CALL line 1827"],
            "crosscheck": "source confirms the binding, but no exact payableCall candidate/entry is present in staging; this is the one direct GT miss",
        },
        {
            "id": "gt-173", "source_parameter_binding": "batch arg[1] data[i] -> abi.decode tuple element[2] poolcall -> _route data; arg[0] selects ROUTE",
            "observed_order": ["batch route branch line 5981", "_route ordinary CALL line 6049"],
            "crosscheck": "matches source and staging order. The target is factory.findPool(base,fyToken) from decoded tuple elements[0:2]; staging target_sources are approximate field aliases and do not prove this target derivation.",
        },
    ]
    return {
        "schema_version": "forwarding-census-evaluation-v1",
        "oracle_integrity": {
            "references_checked": len(integrity),
            "all_hashes_match": all(row["sha256_ok"] for row in integrity),
            "all_line_ranges_exist": all(row["line_range_ok"] for row in integrity),
            "all_witness_statements_match": all(row["statement_ok"] for row in integrity),
            "all_entry_declarations_match_frozen_parser": all(row.get("entry_parser_match", True) for row in integrity),
            "references": integrity,
        },
        "staging": {
            "candidate_count": len(candidates),
            "sample_ids": staging.get("sample_ids", []),
            "selected_candidate_count": len(staging.get("selected_sample_candidates", [])),
        },
        "direct_gt": {
            "matched": sum(row["exact_controlled_call_witness_matched"] for row in direct),
            "registered_business_branch_matched": sum(row["registered_business_branch_matched"] for row in direct),
            "total": len(direct), "cases": direct,
        },
        "composite_gt": composite,
        "manual_source_crosscheck": manual_crosscheck,
        "controls": {
            "exact_callsites_present": sum(row["exact_callsite_present_in_staging"] for row in controls),
            "dynamic_control_paths_present": sum(row["controlled_selector_path_present"] for row in controls),
            "total": len(controls), "cases": controls,
        },
        "interpretation": [
            "The evaluator checks source identity and call-site coverage, not vulnerability validity.",
            "Control matches mean the static syntax candidate was retained; protected-call authorization must be interpreted from the frozen oracle.",
            "Composite ordinal 056 is kept separate and is not counted from disconnected entry and converter records.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staging", type=Path, required=True, help="census staging JSON")
    parser.add_argument("--oracle", type=Path, default=HERE / "oracle.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(_read_json(args.staging), _read_json(args.oracle))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"oracle_integrity={result['oracle_integrity']['all_hashes_match']} references={result['oracle_integrity']['references_checked']} witness_statements={result['oracle_integrity']['all_witness_statements_match']}")
    print(f"direct_gt={result['direct_gt']['matched']}/{result['direct_gt']['total']}")
    print(f"registered_business_branches={result['direct_gt']['registered_business_branch_matched']}/{result['direct_gt']['total']}")
    print(f"composite_connected={result['composite_gt']['connected_entry_delegatecall_final_call_path']}")
    print(f"control_callsites={result['controls']['exact_callsites_present']}/{result['controls']['total']} dynamic_controls={result['controls']['dynamic_control_paths_present']}/{result['controls']['total']}")


if __name__ == "__main__":
    main()
