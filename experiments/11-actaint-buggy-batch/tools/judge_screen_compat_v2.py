"""Validate saved screen answers without inference or changing their verdicts.

Versioned compatibility: recovered read limits, a redundant literal-mode search
error, and an exact full quote whose declared end omits one actually read line.
Historical callers and files are never modified by this module.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

import judge_local_read_v6 as local
import judge_offline_source_recovery_v1 as previous

PROTOCOL_ID = "actaint-screen-finding-compat-v2"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def tool_pairs(events, audit):
    items = [e["item"] for e in events if e.get("type") == "item.completed"
             and e.get("item", {}).get("type") == "mcp_tool_call"]
    require(len(items) == len(audit), "Tool event/audit cardinality differs")
    for item, row in zip(items, audit, strict=True):
        require(item.get("server") == "case_sources" and item.get("tool") == row.get("tool")
                and item.get("arguments") == row.get("arguments"), "Tool event/audit identity differs")
        require(item.get("status") in {"completed", "failed"}, "Unfinished source call")
        require(row.get("ok") is (item["status"] == "completed"), "Tool success/audit differs")
        require(not item.get("error"), "Source host error is not a parameter error")
    return list(zip(items, audit, strict=True))


def detail(item):
    content = (item.get("result") or {}).get("content", [])
    require(len(content) == 1 and content[0].get("type") == "text", "Unexpected source response")
    value = json.loads(content[0]["text"])
    require(isinstance(value, dict), "Invalid source response")
    return value


def recover_search_mode(events, audit, sources):
    """Require a real successful equivalent literal query, even for navigation."""
    pairs = tool_pairs(events, audit)
    paths = {s["path"] for s in sources}
    failures = [(item, row) for item, row in pairs if item["status"] == "failed"]
    require(bool(failures), "No failed search to recover")
    proofs = []
    for item, row in failures:
        args = item["arguments"]
        require(item["tool"] == "search_code" and row.get("error_code") == "invalid_params"
                and isinstance(args, dict) and not set(args) - {"query", "literal", "path", "max_results"}
                and args.get("literal") is False, "Failure is not the supported search-mode error")
        query = args.get("query")
        require(isinstance(query, str) and bool(query.strip())
                and not re.search(r"[.\^$*+?{}\[\]\\|()]", query),
                "Regex semantics cannot be silently interpreted as literal search")
        require(args.get("path") is None or args["path"] in paths, "Search path outside frozen sources")
        limit = args.get("max_results", 20)
        require(type(limit) is int and 1 <= limit <= 50, "Unsupported search limit")
        require(detail(item) == {"ok": False, "error_code": "invalid_params",
                                "message": "Only literal code search is supported"},
                "Search error message differs")
        failed_scope = {args["path"]} if args.get("path") else paths
        equivalents = []
        for success, success_audit in pairs:
            a = success["arguments"]
            if success["status"] != "completed" or success["tool"] != "search_code":
                continue
            scope = {a["path"]} if a.get("path") else paths
            if (a.get("query") != query or a.get("literal", True) is not True
                    or scope != failed_scope or a.get("max_results", 20) != limit):
                continue
            value = detail(success)
            require(value.get("ok") is True and value.get("query_mode") == "literal",
                    "Equivalent literal query did not succeed")
            # A truncated navigation result is retained as truncated; it cannot
            # supply source evidence or establish that a guard is absent.
            equivalents.append({"sequence": success_audit["sequence"],
                                "truncated": value.get("truncated")})
        require(bool(equivalents), "No successful equivalent literal search in this task")
        proofs.append({"rule": "redundant_literal_mode_parameter_error", "arguments": args,
                       "failed_sequence": row["sequence"], "successful_equivalents": equivalents})
    return proofs


def canonical_citations(reply, sources, audit_path, *, allow_missing_end_line):
    out = deepcopy(reply)
    source_map = {s["path"]: s["text"] for s in sources}
    changes = []
    for i, evidence in enumerate(out.get("source_evidence", [])):
        require(evidence.get("source_path") in source_map, "Citation source is not registered")
        lines = source_map[evidence["source_path"]].splitlines()
        lo, hi, quote = evidence["start_line"], evidence["end_line"], evidence["quote"]
        require(type(lo) is int and type(hi) is int and 1 <= lo <= hi <= len(lines),
                "Invalid citation range")
        require(isinstance(quote, str) and bool(quote), "Missing source quote")
        original = deepcopy(evidence)
        block = "\n".join(lines[lo - 1:hi])
        if quote in block:
            continue
        canonical = quote.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
        require(bool(canonical), "Empty canonical quote")
        rules = []
        if canonical not in block:
            require(allow_missing_end_line and hi < len(lines)
                    and canonical == "\n".join(lines[lo - 1:hi + 1]),
                    "Quote is not an exact same-start full-range quote with one missing end line")
            evidence["end_line"] = hi + 1
            rules.append("same_start_exact_full_quote_end_plus_one")
        if quote != canonical:
            evidence["quote"] = canonical
            rules.append("line_endings_only")
        changes.append({"evidence_index": i, "rules": rules,
                        "original": original, "effective": deepcopy(evidence)})
    # This rechecks source hashes, byte-exact quotes, and actual read coverage.
    local.validate_read_screening(out, sources, audit_path)
    require({k: v for k, v in out.items() if k != "source_evidence"}
            == {k: v for k, v in reply.items() if k != "source_evidence"}, "Semantic answer changed")
    return out, changes


def checked_call(prefix, sources, *, allow_new_compat=True):
    prefix = Path(prefix)
    meta = read(prefix.with_suffix(".cli-meta.json"))
    envelope = read(prefix.with_suffix(".codex-reply.json"))
    require(read(prefix.with_suffix(".stage.json"))["stage"] == "screen", "Only screen may be recovered")
    events, errors = local.parent.transport._read_events(prefix.with_suffix(".cli-events.jsonl"))
    analysis = local.parent.transport._analyze(events)
    require(not errors and meta.get("exit_code") == 0 and analysis["completed_turns"] == 1
            and not analysis["failed_turns"] and not any(analysis[k] for k in (
                "startup_notices", "disallowed_activity", "unexplained_item_errors", "transport_errors")),
            "Source host, model turn or transport failure remains fatal")
    require(isinstance(meta.get("usage"), dict) and isinstance(envelope.get("usage"), dict),
            "Missing historical usage")
    audit_path = prefix.with_suffix(".source-reads.jsonl")
    audit = local.parent.read_audit(audit_path)
    pairs = tool_pairs(events, audit)
    failures = [item for item, _ in pairs if item["status"] == "failed"]
    parameter_changes = []
    if failures:
        require(meta.get("status") == "failed" and meta.get("error_category") == "mcp_tool_failed"
                and envelope.get("ok") is False and envelope.get("error_category") == "mcp_tool_failed",
                "Only an explicitly recorded MCP parameter failure is recoverable")
        if all(item["tool"] == "read_lines" for item in failures):
            parameter_changes = [{"rule": "recovered_read_line_limit", "arguments": a}
                                 for a in previous.recovered_line_limit(events, audit, sources)]
        else:
            require(allow_new_compat, "New search compatibility disabled")
            parameter_changes = recover_search_mode(events, audit, sources)
    else:
        require(meta.get("status") == "completed" and envelope.get("ok") is True,
                "No successfully completed response")
    response = local.parent.transport._validate_final(prefix.with_suffix(".cli-final.txt").read_text())
    if envelope.get("ok") is True:
        require(response == json.loads(envelope["content"]), "Final answer and envelope differ")
    fixed, changes = canonical_citations(response, sources, audit_path,
                                        allow_missing_end_line=allow_new_compat)
    return fixed, {"protocol_id": PROTOCOL_ID, "new_model_calls": 0,
                   "original_verdict": response["decision"], "effective_verdict": fixed["decision"],
                   "parameter_recoveries": parameter_changes, "citation_changes": changes,
                   "original_response_sha256": previous.object_sha(response),
                   "effective_response_sha256": previous.object_sha(fixed),
                   "artifacts_sha256": {str(p): sha(p) for p in prefix.parent.glob(prefix.name + ".*")
                                        if p.is_file()}}


class ScreenCompatJudge(local.LocalReadJudge):
    """Opt-in adapter for future runs; no new model retry or live-code mutation."""
    def __call__(self, stage, payload):
        try:
            return super().__call__(stage, payload)
        except ValueError as error:
            if stage != "screen" or str(error) not in {
                "Citation quote does not occur in the claimed source lines",
                "Judge transport failed; original diagnostics retained"}:
                raise
            prefix = self.output / "calls" / f"{self.attempted:04d}"
            reply, proof = checked_call(prefix, self.sources)
            local.parent._new_json(prefix.with_suffix(".screen-compat-v2.json"), proof)
            local.parent._new_json(prefix.with_suffix(".parsed.json"), reply)
            return reply
