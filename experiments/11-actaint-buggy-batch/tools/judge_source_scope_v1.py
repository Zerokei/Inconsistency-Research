"""Exclude approved test-code findings without re-running or relabeling a Judge."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import re

import judge_binary_screen_v1 as binary
from judge_screen_compat_v2 import require


POLICY = "actaint-explicit-mock-scope-v1"


def project(result, pruning_plan):
    require(result["case_id"] == pruning_plan["case_id"], "Scope policy case differs")
    require(not result.get("source_scope_projection"), "Scope projection already applied")
    source_name = pruning_plan["source_path"].removeprefix("buggy/")
    sources = [s for s in result["sources"] if s["path"] == source_name]
    require(len(sources) == 1, "Scope source is not unique")
    source = sources[0]
    require(source["sha256"] == pruning_plan["old_sha256"]
            == hashlib.sha256(source["text"].encode()).hexdigest(), "Frozen source does not match pruning parent")
    blocks = {b["id"]: b for b in result["report_blocks"]}
    excluded_blocks = {}
    for block in blocks.values():
        if block.get("source") != source_name:
            continue
        match = re.fullmatch(re.escape(source_name) + r"#(\d+)-(\d+)", block.get("source_mapping", ""))
        require(match is not None, "Missing block contract source span")
        start, end = map(int, match.groups())
        contract = block.get("contract", "").split("::")[-1]
        for section in pruning_plan["excluded_sections"]:
            if section["start_line"] <= start <= end <= section["end_line"]:
                require(contract in section["contracts"], "Contract name and original section differ")
                excluded_blocks[block["id"]] = section
    out = deepcopy(result)
    excluded = []
    for finding in out["findings"]:
        evidence_blocks = {e["block_id"] for e in finding["evidence"]}
        require(evidence_blocks <= blocks.keys(), "Finding cites an unknown block")
        overlap = evidence_blocks & excluded_blocks.keys()
        if not overlap:
            continue
        require(overlap == evidence_blocks, "Mixed production/mock finding needs an explicit split")
        require(finding["status"] != "known_tp" and not finding.get("human_review")
                and not finding.get("reference_ids"), "Scope removal would discard known GT or a human decision")
        excluded.append({"finding_id": finding["id"], "previous_status": finding["status"],
                         "report_block_ids": sorted(evidence_blocks),
                         "original_sections": sorted({excluded_blocks[b]["original_path"] for b in overlap})})
        finding.update(in_scope=False, status="out_of_scope", verdict_label="检测范围外：测试 Mock",
                       scope_review={"policy_id": POLICY, "basis": "user-authorized source scope exclusion",
                                     "reason": "报告目标唯一落在已明确剔除的原始 contracts/mocks 源码段；不计 TP/FP。"})
    ids = {f["finding_id"] for f in excluded}
    require(bool(ids), "Scope policy matched no findings")
    excluded_errors = [e for e in out.get("errors", []) if e.get("finding_id") in ids]
    out["errors"] = [e for e in out.get("errors", []) if e.get("finding_id") not in ids]
    out["source_scope_projection"] = {"policy_id": POLICY, "case_id": result["case_id"],
        "original_source_sha256": pruning_plan["old_sha256"], "filtered_source_sha256": pruning_plan["sha256"],
        "excluded_findings": excluded, "historical_excluded_errors": excluded_errors,
        "note": "Post-hoc scope projection of the original detector run; not a new clean-input detection.",
        "new_model_calls": 0}
    out["summary"] = binary.summarize(out)
    out["summary"]["source_scope_excluded_findings"] = len(ids)
    for key in ("known_tp", "known_fn", "known_reference_total"):
        require(out["summary"][key] == result["summary"][key], "Known reference metrics changed")
    return out
