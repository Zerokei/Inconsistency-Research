"""Source screening independent of GT attribution, bound to the reported target.

No transport is imported here. Callers inject an explicitly budgeted ask function.
Old evidence, attribution, known-reference metrics and human reviews are immutable.
"""
from __future__ import annotations

from copy import deepcopy
import re

import judge_rules_v1 as rules

binary, legacy, v6 = rules.binary, rules.legacy, rules.v6
PROTOCOL_ID = "actaint-scoped-screen-v1"
SCREEN_PROTOCOL_ID = "actaint-screen-local-read-v6"
PENDING = {"alignment_unresolved", "evaluation_incomplete", "screening_required"}
IDENT = r"[A-Za-z_$][A-Za-z0-9_$]*"


def _masked(text: str) -> str:
    """Mask comments/string literals while retaining offsets and newlines."""
    pattern = r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\[\s\S]|[^"\\])*"|\'(?:\\[\s\S]|[^\'\\])*\''
    return re.sub(pattern, lambda m: re.sub(r"[^\n\r]", " ", m.group()), text)


def _body_end(code: str, start: int) -> int:
    token = re.search(r"[;{]", code[start:])
    legacy.require(token is not None, "Target declaration has no body/terminator")
    at = start + token.start()
    if code[at] == ";":
        return at + 1
    depth = 0
    for pos in range(at, len(code)):
        depth += (code[pos] == "{") - (code[pos] == "}")
        if depth == 0:
            return pos + 1
    raise ValueError("Unbalanced target source")


def _functions(text: str, contract: str, lo: int, hi: int) -> list[dict]:
    code = _masked(text)
    start = sum(len(line) for line in text.splitlines(keepends=True)[:lo - 1])
    stop = sum(len(line) for line in text.splitlines(keepends=True)[:hi])
    declaration = re.search(r"\b(?:contract|library|interface)\s+" + re.escape(contract) + r"\b", code[start:stop])
    legacy.require(declaration is not None, "Report contract is absent from its source range")
    at = start + declaration.start()
    legacy.require(code.count("\n", 0, at) + 1 == lo,
                   "Report source range does not start at the named contract")
    end = _body_end(code, start + declaration.end())
    legacy.require(code.count("\n", 0, end - 1) + 1 == hi,
                   "Report source range does not end at the named contract")
    declarations = list(re.finditer(r"\b(function|modifier)\s+(" + IDENT + r")\s*\(", code[at:end]))
    out = []
    for match in declarations:
        begin = at + match.start()
        finish = _body_end(code, at + match.end())
        legacy.require(finish <= end, "Function escapes its reported contract")
        out.append({"name": match.group(2), "start_line": code.count("\n", 0, begin) + 1,
                    "end_line": code.count("\n", 0, finish - 1) + 1})
    return out


def build_scope(finding: dict, blocks: list[dict], sources: list[dict]) -> list[dict]:
    """Use detector provenance, not normalized prose/GT, to locate the target.

Function labels are extracted only from the exact quoted report record. If a
label cannot be located (including inherited-only methods), fail closed rather
than choose an unrelated same-name declaration. Overloads remain explicit.
"""
    binary._checked_sources({"sources": sources})
    block_map = v6._block_map(blocks)
    v6._validate_report_evidence(finding["evidence"], block_map)
    source_map = {s["path"]: s for s in sources}
    targets, seen = [], set()
    for item in finding["evidence"]:
        block = block_map[item["block_id"]]
        mapping = re.fullmatch(r"(.+)#([1-9][0-9]*)-([1-9][0-9]*)", block.get("source_mapping", ""))
        legacy.require(mapping is not None, "Report lacks an exact contract source range")
        path, lo, hi = mapping.group(1), int(mapping.group(2)), int(mapping.group(3))
        legacy.require(path == block.get("source") and path in source_map,
                       "Report source mapping differs from frozen sources")
        contract = block.get("contract", "").split("::")[-1]
        legacy.require(re.fullmatch(IDENT, contract) is not None, "Invalid reported contract name")
        source = source_map[path]
        legacy.require(1 <= lo <= hi <= len(source["text"].splitlines()), "Invalid report source range")
        functions = _functions(source["text"], contract, lo, hi)
        # Evidence may be just the Description portion of a structured record.
        records = [line for line in block["text"].splitlines() if item["quote"] in line]
        names = set()
        for record in records:
            label = re.search(r"\{\s*Function\s*:\s*`?(" + IDENT + r")", record)
            if label:
                names.add(label.group(1))
        legacy.require(len(names) <= 1, "Evidence occurs in multiple function records; target is ambiguous")
        selected = [f for f in functions if f["name"] in names]
        legacy.require(not names or selected, "Reported function not declared within reported contract")
        # No fabricated function inference: unlabelled prose is contract-bound.
        key = (item["block_id"], tuple(sorted(names)))
        if key in seen:
            continue
        seen.add(key)
        targets.append({"target_id": f"T-{len(targets) + 1}", "block_id": item["block_id"],
                        "source_path": path, "source_sha256": source["sha256"],
                        "contract_name": contract, "start_line": lo, "end_line": hi,
                        "reported_functions": selected,
                        "report_kind": "static_tx_origin" if block.get("kind") == "tx_origin_final"
                        else "detector_report"})
    legacy.require(bool(targets), "No locatable reported target")
    return targets


def screen_payload(result: dict, finding: dict) -> dict:
    return {"finding": {k: deepcopy(finding[k]) for k in rules.FINDING_FIELDS},
            "sources": v6._source_lines(result["sources"]),
            "neutral_context": result.get("neutral_context", ""),
            "report_scope": build_scope(finding, result["report_blocks"], result["sources"])}


def base_reply(reply: dict) -> dict:
    return {key: deepcopy(reply[key]) for key in binary.SCREEN_FIELDS.split()}


def validate_screening(reply: dict, sources: list[dict], scope: list[dict]) -> dict:
    legacy.keys(reply, binary.SCREEN_FIELDS + " target_checks")
    binary.validate_screening(base_reply(reply), sources)
    checks = legacy.unique_ids(reply["target_checks"], "target_id")
    targets = legacy.unique_ids(scope, "target_id")
    legacy.require(set(checks) == set(targets), "Screen must account for every reported target")
    for tid, check in checks.items():
        legacy.keys(check, "target_id contract_name function_name source_evidence_indices reason")
        target = targets[tid]
        legacy.require(check["contract_name"] == target["contract_name"], "Screen switched reported contract")
        legacy.text(check["reason"])
        legacy.require(isinstance(check["function_name"], str), "Invalid checked function name")
        intervals = target["reported_functions"]
        if intervals:
            intervals = [row for row in intervals if row["name"] == check["function_name"]]
            legacy.require(bool(intervals), "Screen switched reported function")
        else:
            intervals = [target]
        indices = check["source_evidence_indices"]
        legacy.array(indices)
        legacy.require(bool(indices) and all(type(i) is int for i in indices)
                       and len(indices) == len(set(indices)), "Target requires unique primary source evidence")
        for index in indices:
            legacy.require(0 <= index < len(reply["source_evidence"]), "Invalid target citation index")
            cite = reply["source_evidence"][index]
            legacy.require(cite["source_path"] == target["source_path"]
                           and any(row["start_line"] <= cite["start_line"] <= cite["end_line"] <= row["end_line"]
                                   for row in intervals),
                           "Primary citation lies outside the reported contract/function")
    return reply


def summarize(result: dict) -> dict:
    out = binary.summarize(result)
    # Source validity and GT attribution are separate axes. Never erase the
    # original unresolved relation or assert that a screened claim is GT-extra.
    align = {row["finding_id"]: row for row in result.get("alignment", [])}
    pending = [f["id"] for f in result["findings"]
               if f.get("status") == "possible_tp" and align.get(f["id"], {}).get("relation") in {"mixed", "unresolved"}]
    source_complete = (result.get("extraction_status") == "complete"
                       and not out["operational_incomplete_count"]
                       and not any(e.get("stage") == "screen" for e in result.get("errors", [])))
    out.update(source_screening_complete=source_complete,
               attribution_pending_finding_ids=pending,
               attribution_pending_count=len(pending),
               attribution_note="Source verdicts do not change GT matching; possible_tp may still overlap known GT.")
    return out


def _attach(result: dict, finding: dict, payload: dict, reply: dict) -> None:
    validate_screening(reply, result["sources"], payload["report_scope"])
    finding.update(screening=base_reply(reply), screening_status=reply["decision"], status=reply["decision"],
                   verdict_label=binary.LABELS[reply["decision"]],
                   screen_scope=deepcopy(payload["report_scope"]),
                   screen_target_checks=deepcopy(reply["target_checks"]),
                   screen_scope_protocol_id=PROTOCOL_ID)


def recovery_payloads(parent: dict, finding_ids: list[str]) -> dict:
    """Validate the whole selection before any source check is dispatched."""
    binary._checked_sources(parent)
    legacy.require(parent.get("extraction_status") == "complete", "Normalize must be complete")
    legacy.require(bool(finding_ids) and len(finding_ids) == len(set(finding_ids)), "Select unique pending finding IDs")
    by_id = legacy.unique_ids(parent["findings"], "id")
    align = {row["finding_id"]: row for row in parent.get("alignment", [])}
    payloads = {}
    for fid in finding_ids:
        legacy.require(fid in by_id, "Unknown selected finding")
        finding = by_id[fid]
        legacy.require(finding.get("in_scope") and finding.get("status") in PENDING
                       and not finding.get("human_review"), "Cannot replace completed/out-of-scope/human finding")
        legacy.require(align.get(fid, {}).get("relation") in {"unmatched", "unresolved"},
                       "Known/mixed/unvalidated attribution is not eligible for whole-finding screen")
        # Prepare all requests before the first model dispatch.
        payloads[fid] = screen_payload(parent, finding)
    return payloads


def recover_findings(parent: dict, finding_ids: list[str], ask) -> dict:
    """Explicitly resume selected incomplete findings once; never redo good ones."""
    payloads = recovery_payloads(parent, finding_ids)
    by_id = {f["id"]: f for f in parent["findings"]}
    out = deepcopy(parent)
    out["screen_scope_protocol_id"] = PROTOCOL_ID
    history = {"selected_finding_ids": deepcopy(finding_ids), "attempted": [], "succeeded": [], "failed": [],
               "previous_findings": [deepcopy(by_id[fid]) for fid in finding_ids],
               "automatic_retries": 0}
    out.setdefault("screen_recovery_history", []).append(history)
    for finding in out["findings"]:
        fid = finding["id"]
        if fid not in payloads:
            continue
        history["attempted"].append(fid)
        try:
            reply = ask("screen", deepcopy(payloads[fid]))
            _attach(out, finding, payloads[fid], reply)
            previous_errors = [e for e in out.get("errors", []) if e.get("stage") == "screen" and e.get("finding_id") == fid]
            out.setdefault("resolved_error_history", []).extend(deepcopy(previous_errors))
            out["errors"] = [e for e in out.get("errors", []) if e not in previous_errors]
            history["succeeded"].append(fid)
        except Exception as error:
            finding.update(status="evaluation_incomplete", screening_status="evaluation_incomplete")
            out.setdefault("errors", []).append({"stage": "screen", "finding_id": fid,
                    "error_type": type(error).__name__, "message": str(error), "protocol_id": PROTOCOL_ID})
            history["failed"].append(fid)
            # Transport/resource/budget circuit breakers on the injected runner
            # stop further dispatch; pending findings retain their original state.
            if getattr(ask, "blocked_reason", None):
                history["stopped_reason"] = ask.blocked_reason
                break
    out["summary"] = summarize(out)
    return out


def evaluate(bundle: dict, ask) -> dict:
    """Fresh evaluations reuse frozen matching but scope every new source check."""
    checked = {}

    def routed(stage, payload):
        if stage != "screen":
            return ask(stage, payload)
        scoped = screen_payload(bundle, payload["finding"])
        reply = ask(stage, scoped)
        validate_screening(reply, bundle["sources"], scoped["report_scope"])
        checked[payload["finding"]["id"]] = (scoped, deepcopy(reply))
        return base_reply(reply)

    result = rules.evaluate(bundle, routed)
    result["screen_scope_protocol_id"] = PROTOCOL_ID
    for finding in result["findings"]:
        if finding["id"] in checked:
            payload, reply = checked[finding["id"]]
            _attach(result, finding, payload, reply)
    unresolved = {row["finding_id"] for row in result["alignment"]
                  if row["relation"] in {"unmatched", "unresolved"}}
    for finding in list(result["findings"]):
        if finding["id"] not in unresolved or finding["status"] != "alignment_unresolved":
            continue
        if getattr(ask, "blocked_reason", None):
            break
        try:
            result = recover_findings(result, [finding["id"]], ask)
        except ValueError as error:
            result.setdefault("source_scope_pending", []).append({"finding_id": finding["id"], "reason": str(error)})
    result["summary"] = summarize(result)
    return result
