#!/usr/bin/env python3
"""Generate structural authorization-relation candidates from frozen inputs.

This is a high-recall navigation aid, not a vulnerability verdict. It reads
only ``inputs/index.json``, each indexed bundle and its scope sidecar. A rule
match means that a relation deserves review; it does not prove exploitability,
policy intent, or a missing authorization check.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Iterable


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
INPUTS = HERE / "inputs"
INDEX_PATH = INPUTS / "index.json"


class CandidateInputError(ValueError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_input_path(relative: str) -> Path:
    path = (ROOT / relative).resolve()
    try:
        path.relative_to(INPUTS.resolve())
    except ValueError as exc:
        raise CandidateInputError(f"indexed input escaped experiment inputs: {relative}") from exc
    if not path.is_file():
        raise CandidateInputError(f"indexed input missing: {relative}")
    return path


def _line_no(source: str, offset: int) -> int:
    return source.count("\n", 0, offset) + 1


def _mask_comments_and_strings(source: str) -> str:
    """Mask comments and string literals while preserving offsets/newlines."""
    chars = list(source)
    state = "code"
    quote = ""
    index = 0
    while index < len(chars):
        char = chars[index]
        nxt = chars[index + 1] if index + 1 < len(chars) else ""
        if state == "code":
            if char == "/" and nxt == "/":
                chars[index] = chars[index + 1] = " "
                state = "line"
                index += 2
                continue
            if char == "/" and nxt == "*":
                chars[index] = chars[index + 1] = " "
                state = "block"
                index += 2
                continue
            if char in {"'", '"'}:
                quote = char
                chars[index] = " "
                state = "string"
        elif state == "line":
            if char == "\n":
                state = "code"
            else:
                chars[index] = " "
        elif state == "block":
            if char == "*" and nxt == "/":
                chars[index] = chars[index + 1] = " "
                state = "code"
                index += 2
                continue
            if char != "\n":
                chars[index] = " "
        else:
            if char == "\\":
                chars[index] = " "
                if index + 1 < len(chars) and chars[index + 1] != "\n":
                    chars[index + 1] = " "
                index += 2
                continue
            if char == quote:
                chars[index] = " "
                state = "code"
            elif char != "\n":
                chars[index] = " "
        index += 1
    return "".join(chars)


def _extract_bundle(bundle: str, *, sample_id: str, expected_hash: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    actual_hash = sha256(bundle.encode())
    if actual_hash != expected_hash:
        raise CandidateInputError(f"bundle hash mismatch for {sample_id}")
    prefix = "BEGIN NEUTRAL SMART-CONTRACT SAMPLE\n"
    meta_start = len(prefix)
    meta_end = bundle.find("\nEND SAMPLE METADATA\n", meta_start)
    if not bundle.startswith(prefix) or meta_end < 0:
        raise CandidateInputError(f"malformed neutral bundle for {sample_id}")
    metadata = json.loads(bundle[meta_start:meta_end])
    if metadata.get("sample_id") != sample_id:
        raise CandidateInputError(f"neutral sample identity mismatch for {sample_id}")
    rest = bundle[meta_end + len("\nEND SAMPLE METADATA\n"):]
    marker = re.compile(r"\n?BEGIN SOLIDITY SOURCE (.+?) SHA256 ([0-9a-f]{64})\n")
    matches = list(marker.finditer(rest))
    sources = []
    for index, match in enumerate(matches):
        body_start = match.end()
        body_end = matches[index + 1].start() if index + 1 < len(matches) else len(rest)
        body = rest[body_start:body_end]
        end_marker = "\nEND SOLIDITY SOURCE\n"
        if body.endswith(end_marker):
            body = body[:-len(end_marker)]
        digest = sha256(body.encode())
        if digest != match.group(2):
            raise CandidateInputError(f"source-section hash mismatch in {sample_id}/{match.group(1)}")
        sources.append({"file": match.group(1), "sha256": digest, "source": body})
    if not sources:
        raise CandidateInputError(f"no Solidity source sections in {sample_id}")
    return metadata, sources


def _scope_sections(scope: dict[str, Any], file: str) -> list[tuple[int, int]]:
    for source in scope.get("sources", []):
        if source.get("display_name") == file:
            target_scope = source.get("target_scope")
            if not target_scope:
                return []
            spans = []
            for section in target_scope.get("dependency_only_sections", []):
                spans.append((section["start_line"], section["end_line"]))
            return spans
    raise CandidateInputError(f"source missing from indexed scope sidecar: {file}")


def _dependency_only(line: int, spans: list[tuple[int, int]]) -> bool:
    return any(start <= line <= end for start, end in spans)


def _iter_functions(source: str) -> Iterable[dict[str, Any]]:
    """Extract function/modifier blocks with brace-aware matching."""
    masked = _mask_comments_and_strings(source)
    declaration = re.compile(
        r"\b(function|modifier)\s*([A-Za-z_$][\w$]*)?\s*\((.*?)\)\s*([^;{}]*)([;{])",
        re.DOTALL,
    )
    for match in declaration.finditer(masked):
        if match.group(5) != "{":
            continue
        opening = match.end() - 1
        depth = 0
        closing = None
        for pos in range(opening, len(masked)):
            if masked[pos] == "{":
                depth += 1
            elif masked[pos] == "}":
                depth -= 1
                if depth == 0:
                    closing = pos
                    break
        if closing is None:
            continue
        body = source[opening + 1:closing]
        header = source[match.start():opening]
        yield {
            "kind": match.group(1),
            "name": match.group(2) or "fallback",
            "params": match.group(3),
            "header": header,
            "body": body,
            "start": match.start(),
            "body_start": opening + 1,
            "end": closing,
            "start_line": _line_no(source, match.start()),
            "end_line": _line_no(source, closing),
        }


def _evidence(source: str, start: int, end: int, *, file: str, source_hash: str) -> dict[str, Any]:
    start_line = _line_no(source, start)
    end_line = _line_no(source, max(start, end - 1))
    excerpt = source[start:end].strip()
    if len(excerpt) > 900:
        excerpt = excerpt[:897] + "..."
    return {
        "file": file,
        "start_line": start_line,
        "end_line": end_line,
        "source_sha256": source_hash,
        "quote": excerpt,
    }


def _candidate(rule: str, title: str, detail: str, *, sample_id: str,
               source: str, file: str, source_hash: str, start: int,
               end: int, spans: list[tuple[int, int]], confidence: str = "low") -> dict[str, Any] | None:
    line = _line_no(source, start)
    if _dependency_only(line, spans):
        return None
    return {
        "rule": rule,
        "title": title,
        "sample_id": sample_id,
        "status": "structural_candidate_requires_review",
        "confidence": confidence,
        "reason": detail,
        "source_refs": [_evidence(source, start, end, file=file, source_hash=source_hash)],
        "limitations": [
            "Structural pattern only; no path-feasibility, alias, policy-intent, or exploitability proof.",
            "A candidate is not a vulnerability verdict.",
        ],
    }


def _rules_for_function(function: dict[str, Any], source: str, *, sample_id: str,
                        file: str, source_hash: str, spans: list[tuple[int, int]]) -> list[dict[str, Any]]:
    body = function["body"]
    header = function["header"]
    masked_body = _mask_comments_and_strings(body)
    start = function["start"]
    end = function["end"] + 1
    found: list[dict[str, Any]] = []

    # Zero/default-valued address comparisons combined with a caller/identity
    # comparison are worth inspecting; this deliberately does not infer a bug.
    identity_comparisons = len(re.findall(r"(?:==|!=)", masked_body)) >= 2
    caller_identity = bool(re.search(r"\bmsg\s*\.\s*sender\b", masked_body))
    relation_aliases = bool(re.search(r"\b(?:owner|vaultOwner|proxy|mimoProxy|caller|operator)\b", masked_body, re.I))
    explicit_zero = bool(re.search(r"\baddress\s*\(\s*0\s*\)|\b0x0{40}\b", body, re.I))
    default_like_identity_relation = (identity_comparisons and caller_identity and relation_aliases
                                      and bool(re.search(r"\b(?:owner|proxy|registry|vaultsData|getCurrentProxy)\b", masked_body, re.I)))
    if ((explicit_zero or default_like_identity_relation)
            and re.search(r"\b(msg\s*\.\s*sender|caller|owner|proxy|operator)\b", body, re.I)
            and re.search(r"(?:&&|\|\|).{0,240}(?:==|!=)|(?:==|!=).{0,240}(?:&&|\|\|)", masked_body, re.S)):
        item = _candidate(
            "default_zero_identity_comparison", "Address identity comparison includes a zero/default value",
            "Check whether a missing record and a caller identity can both map to zero, making equality or inequality an unreliable authorization proof.",
            sample_id=sample_id, source=source, file=file, source_hash=source_hash,
            start=start, end=end, spans=spans,
        )
        if item:
            found.append(item)

    # A function carrying external bytes and forwarding it into a low-level
    # call creates a cross-frame authority transition to review.
    has_bytes_parameter = bool(re.search(r"\bbytes(?:\s+calldata|\s+memory)?\s+[A-Za-z_$][\w$]*", header))
    has_low_level_call = bool(re.search(r"\.\s*(?:call|delegatecall)\s*(?:\{|\()", masked_body))
    if has_bytes_parameter and has_low_level_call:
        item = _candidate(
            "arbitrary_calldata_cross_identity_call", "Caller-supplied bytes reach a low-level call",
            "Trace the caller-controlled payload, target identity, call-frame sender, authorization guard and downstream sensitive effect.",
            sample_id=sample_id, source=source, file=file, source_hash=source_hash,
            start=start, end=end, spans=spans,
        )
        if item:
            found.append(item)

    # Caller-selectable `from` values in transferFrom are distinct from
    # msg.sender and should be checked against an explicit delegation relation.
    if re.search(r"\btransferFrom\s*\(", masked_body):
        transfer = re.search(r"\btransferFrom\s*\(([^;{}]*?)\)", masked_body, re.S)
        if transfer:
            args = transfer.group(1).split(",")
            first_arg = args[0].strip() if args else ""
            param_names = {p.strip().split()[-1].replace("memory", "").replace("calldata", "")
                           for p in function["params"].split(",") if p.strip()}
            if (first_arg and "msg.sender" not in first_arg
                    and (first_arg in param_names or re.search(r"\b(router|owner|payer|from)\b", first_arg, re.I))):
                item = _candidate(
                    "caller_selected_transfer_from_payer", "transferFrom payer differs from the immediate caller",
                    "Determine whether the payer granted authority to this spender and whether the external caller can select the payer independently of the asset owner or beneficiary.",
                    sample_id=sample_id, source=source, file=file, source_hash=source_hash,
                    start=start + transfer.start(), end=start + transfer.end(), spans=spans,
                )
                if item:
                    found.append(item)

    # ERC721 authorization commonly requires both token owner/operator status
    # and the recipient contract's transfer approval. Compare their subjects.
    if re.search(r"\bisApprovedOrOwner\s*\(\s*msg\s*\.\s*sender", masked_body) and re.search(
            r"\bisApprovedForAll\s*\(\s*msg\s*\.\s*sender", masked_body):
        item = _candidate(
            "erc721_owner_operator_subject_mismatch", "ERC721 owner/operator checks use the current caller as subject",
            "Compare the principal accepted by isApprovedOrOwner with the principal queried for operator approval; token ownership and operator permission may belong to different addresses.",
            sample_id=sample_id, source=source, file=file, source_hash=source_hash,
            start=start, end=end, spans=spans,
        )
        if item:
            found.append(item)

    # A chain/domain identifier in a function combined with address-only key
    # usage elsewhere in the same lexical function is a narrow structural hint.
    has_chain_domain = bool(re.search(r"\b(?:chainId|srcChainId|sourceChain|domainId)\b", header + body))
    address_only_key = bool(re.search(r"\[[^\]\n]*(?:_?user|_?owner|address)[^\]\n]*\]", masked_body, re.I))
    address_only_identity_call = bool(re.search(
        r"\b(?:fetchVirtualAccount|getUserAccount)\s*\(\s*[^,;]+?\)",
        masked_body,
        re.I | re.S,
    ))
    if has_chain_domain and (address_only_key or address_only_identity_call):
        item = _candidate(
            "identity_domain_key_omission", "Address-keyed identity operation also carries a domain identifier",
            "Check whether the chain/domain value is included in the storage lookup, identity-resolver call, CREATE2 salt, cache key and later authorization identity.",
            sample_id=sample_id, source=source, file=file, source_hash=source_hash,
            start=start, end=end, spans=spans,
        )
        if item:
            found.append(item)

    # CREATE2 or deterministic-salt deployment in an externally callable
    # function is reviewed as a workflow/preemption surface, not automatically
    # reported as a vulnerability.
    if (re.search(r"\bcreate2\b|\bsalt\s*:\s*", masked_body)
            or re.search(r"\bnew\s+[A-Za-z_$][\w$]*\s*\{\s*salt\s*:", masked_body)):
        visibility = re.search(r"\b(public|external|internal|private)\b", header)
        if visibility and visibility.group(1) in {"public", "external"}:
            item = _candidate(
                "public_deterministic_creation_substep", "Externally callable deterministic deployment substep",
                "Check whether an earlier transaction can occupy a deterministic address or namespace needed by a separately authorized complete workflow.",
                sample_id=sample_id, source=source, file=file, source_hash=source_hash,
                start=start, end=end, spans=spans,
            )
            if item:
                found.append(item)

    # Guards named for an allowed caller and owner guards coexist in a source
    # file; record a candidate when this function uses onlyOwner and the
    # lexical source also defines an allowed caller relation.
    function_name = re.escape(function["name"])
    called_from_another_frame = bool(re.search(rf"\.\s*{function_name}\s*\(", _mask_comments_and_strings(source)))
    if (re.search(r"\bonlyOwner\b", header)
            and re.search(r"\ballowedCaller\b|\bonlyAllowedCaller\b", source)
            and called_from_another_frame):
        item = _candidate(
            "allowed_caller_owner_guard_mismatch", "Owner guard appears alongside an allowed-caller relation",
            "Compare this guard with the configured cross-contract caller and the actual callers of the function; owner and allowed contract may be distinct principals.",
            sample_id=sample_id, source=source, file=file, source_hash=source_hash,
            start=start, end=end, spans=spans,
        )
        if item:
            found.append(item)

    return found


def _sibling_gate_candidates(source: str, functions: list[dict[str, Any]], *, sample_id: str,
                             file: str, source_hash: str,
                             spans: list[tuple[int, int]]) -> list[dict[str, Any]]:
    """Find same-contract functions with shared effects and different guards.

    Work is linear in source size plus the number of indexed effects. Avoid
    all-pairs comparisons: large flattened contracts can contain thousands of
    functions and the candidate pass must remain cheap and predictable.
    """
    masked_source = _mask_comments_and_strings(source)
    contract_pattern = re.compile(r"\b(?:contract|library)\s+[A-Za-z_$][\w$]*[^{}]*\{")
    contracts = []
    for match in contract_pattern.finditer(masked_source):
        opening = match.end() - 1
        depth = 0
        closing = len(masked_source)
        for pos in range(opening, len(masked_source)):
            if masked_source[pos] == "{":
                depth += 1
            elif masked_source[pos] == "}":
                depth -= 1
                if depth == 0:
                    closing = pos
                    break
        contracts.append((opening, closing))

    by_contract: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for function in functions:
        if function["kind"] != "function":
            continue
        owner = next((span for span in contracts if span[0] < function["start"] < span[1]), None)
        if owner is not None:
            by_contract.setdefault(owner, []).append(function)

    effects_pattern = re.compile(r"\b(?:transferFrom|transfer|approve|call|delegatecall|create2|emit)\b")
    candidates = []
    for contract_functions in by_contract.values():
        by_effect: dict[str, dict[str, list[dict[str, Any]]]] = {}
        for function in contract_functions:
            body_masked = _mask_comments_and_strings(function["body"])
            effects = set(effects_pattern.findall(body_masked))
            if not effects:
                continue
            is_external = bool(re.search(r"\b(?:public|external)\b", function["header"]))
            if not is_external:
                continue
            has_guard = bool(re.search(
                r"\bonly[A-Z]\w*\b|\b(?:auth|requiresApprovedCaller|requiresBridgeAgent|onlyAllowedCaller)\b",
                function["header"],
            ) or re.search(
                r"(?:msg\s*\.\s*sender|ownerOf\s*\(|hasRole\s*\(|isApproved(?:ForAll)?\s*\()\s*(?:==|!=)|(?:==|!=)\s*(?:msg\s*\.\s*sender|ownerOf\s*\(|hasRole\s*\(|isApproved(?:ForAll)?\s*\()",
                function["body"], re.S,
            ))
            bucket = "guarded" if has_guard else "unguarded"
            for effect in effects:
                by_effect.setdefault(effect, {"guarded": [], "unguarded": []})[bucket].append(function)
        emitted = set()
        for effect, buckets in by_effect.items():
            if not buckets["guarded"] or not buckets["unguarded"]:
                continue
            guarded_names = sorted({fn["name"] for fn in buckets["guarded"]})
            # Emit at most one candidate per unguarded function. Multiple
            # related functions/effects are attached as context, not duplicated.
            for target in buckets["unguarded"]:
                key = target["start"]
                if key in emitted:
                    continue
                shared_effects = sorted(
                    name for name, group in by_effect.items()
                    if any(fn["start"] == target["start"] for fn in group["unguarded"])
                    and group["guarded"]
                )
                if effect not in shared_effects:
                    continue
                item = _candidate(
                    "sibling_gate_coverage_difference", "Sibling operations with shared effects have different visible guards",
                    f"Compare this unguarded operation with guarded sibling(s) {', '.join(guarded_names[:8])} along shared effects {', '.join(shared_effects)}; differences may be intentional or may expose an alternate path.",
                    sample_id=sample_id, source=source, file=file, source_hash=source_hash,
                    start=target["start"], end=target["end"] + 1, spans=spans,
                )
                if item:
                    item["related_symbols"] = guarded_names[:12]
                    item["shared_effects"] = shared_effects
                    candidates.append(item)
                emitted.add(key)
    return candidates


def candidates_for_sample(sample_id: str, *, index_path: Path = INDEX_PATH) -> dict[str, Any]:
    index_data = json.loads(index_path.read_text(encoding="utf-8"))
    group = next((item for item in index_data.get("groups", []) if item.get("sample_id") == sample_id), None)
    if group is None:
        raise CandidateInputError(f"unknown sample_id in frozen index: {sample_id}")
    bundle_path = _safe_input_path(group["bundle_path"])
    bundle_bytes = bundle_path.read_bytes()
    if sha256(bundle_bytes) != group.get("bundle_sha256"):
        raise CandidateInputError(f"bundle integrity mismatch for {sample_id}")
    scope_path = _safe_input_path(group["scope_path"])
    scope = json.loads(scope_path.read_text(encoding="utf-8"))
    if scope.get("sample_id") != sample_id:
        raise CandidateInputError(f"scope identity mismatch for {sample_id}")
    metadata, sources = _extract_bundle(bundle_bytes.decode("utf-8"), sample_id=sample_id,
                                        expected_hash=group["bundle_sha256"])
    source_map = {item["display_name"]: item for item in group.get("sources", [])}
    findings: list[dict[str, Any]] = []
    for source_item in sources:
        registered = source_map.get(source_item["file"])
        if not registered or registered.get("sha256") != source_item["sha256"]:
            raise CandidateInputError(f"source not registered by hash: {sample_id}/{source_item['file']}")
        spans = _scope_sections(scope, source_item["file"])
        source = source_item["source"]
        functions = list(_iter_functions(source))
        for function in functions:
            findings.extend(_rules_for_function(function, source, sample_id=sample_id,
                                                file=source_item["file"],
                                                source_hash=source_item["sha256"], spans=spans))
        findings.extend(_sibling_gate_candidates(source, functions, sample_id=sample_id,
                                                 file=source_item["file"],
                                                 source_hash=source_item["sha256"], spans=spans))
    # Deterministic dedupe: same rule and same source span are one candidate.
    deduped: dict[tuple[str, str, int, int], dict[str, Any]] = {}
    for item in findings:
        ref = item["source_refs"][0]
        key = (item["rule"], ref["file"], ref["start_line"], ref["end_line"])
        if key not in deduped:
            deduped[key] = item
    ordered = sorted(deduped.values(), key=lambda item: (
        item["source_refs"][0]["file"], item["source_refs"][0]["start_line"], item["rule"]
    ))
    for ordinal, item in enumerate(ordered, 1):
        item["candidate_id"] = f"{sample_id}-candidate-{ordinal:04d}"
    return {
        "schema_version": 1,
        "sample_id": sample_id,
        "input_bundle_sha256": group["bundle_sha256"],
        "candidate_count": len(ordered),
        "candidates": ordered,
        "coverage_limits": [
            "Regex/lexical screening only; it does not replace compiler AST, interprocedural analysis, symbolic execution, or policy review.",
            "Candidates are not TP labels and absence of a candidate is not evidence of safety.",
            "Dependency-only sections are included as context but excluded as candidate sources by their bound source-line spans.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", choices=[item["sample_id"] for item in json.loads(INDEX_PATH.read_text())["groups"]])
    parser.add_argument("--output-dir", type=Path, default=HERE / "results" / "candidates-v1")
    args = parser.parse_args()
    index = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    selected = [item["sample_id"] for item in index["groups"] if args.sample is None or item["sample_id"] == args.sample]
    for sample_id in selected:
        result = candidates_for_sample(sample_id)
        path = args.output_dir / f"{sample_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        encoded = (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode()
        if path.exists():
            raise CandidateInputError(f"refusing to overwrite candidate output: {path}")
        path.write_bytes(encoded)
        print(f"{sample_id}: {result['candidate_count']} structural candidates -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

