"""Project cumulative source cleanups onto frozen report coordinates, without inference."""
from collections import defaultdict
from copy import deepcopy
import hashlib
import re

import judge_binary_screen_v1 as binary
from judge_screen_compat_v2 import require

POLICY = "actaint-cumulative-test-source-scope-v3"
MARKER = re.compile(r"^// File ([^\r\n]+)\r?$", re.M)


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def project(result, transitions, dependency_scopes=None):
    """Each transition includes a sealed plan, literal before/after text, and line map."""
    require(bool(transitions) or bool(dependency_scopes), "Missing source transitions")
    by_source = defaultdict(list)
    for transition in transitions:
        plan = transition["plan"]
        require(plan["case_id"] == result["case_id"], "Transition case differs")
        by_source[plan["source_path"].removeprefix("buggy/")].append(transition)
    for name in dependency_scopes or {}:
        by_source.setdefault(name, [])
    original_sections, chains = {}, {}
    for name, chain in by_source.items():
        sources = [s for s in result["sources"] if s["path"] == name]
        require(len(sources) == 1, "Frozen source is not unique")
        source = sources[0]
        require(sha(source["text"]) == source["sha256"], "Frozen source hash differs")
        text = source["text"]
        markers = list(MARKER.finditer(text))
        origin = {}
        for i, marker in enumerate(markers):
            end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
            value = text[marker.start():end]
            path = marker.group(1)
            require(path not in origin, "Duplicate original section")
            origin[path] = {"original_path": path, "start_line": text.count("\n", 0, marker.start()) + 1,
                "end_line": text.count("\n", 0, end) + (0 if text[:end].endswith("\n") else 1),
                "sha256": sha(value), "contracts": re.findall(r"^\s*(?:abstract\s+)?(?:contract|library|interface)\s+(\w+)", value, re.M)}
        selected, records = {}, []
        for transition in chain:
            plan = transition["plan"]
            require(text == transition["original_text"] and sha(text) == plan["old_sha256"], "Source hash chain is discontinuous")
            require(sha(transition["filtered_text"]) == plan["sha256"], "Filtered source hash differs")
            lines = text.splitlines(keepends=True)
            removed = set()
            for section in plan["excluded_sections"]:
                path = section["original_path"]
                require(path not in selected and path in origin, "Repeated or unknown source section")
                require(origin[path]["sha256"] == section["sha256"] and origin[path]["contracts"] == section["contracts"], "Original section changed across cleanups")
                removed.update(range(section["start_line"], section["end_line"] + 1))
                selected[path] = origin[path]
            retained = [n for n in range(1, len(lines) + 1) if n not in removed]
            mapping = {int(k): v for k, v in transition["line_map"].items()}
            require(mapping == {n: i for i, n in enumerate(retained, 1)}, "Source line map differs")
            require("".join(lines[n - 1] for n in retained) == transition["filtered_text"], "Transition changes retained bytes")
            records.append({"run": transition["run"], "original_source_sha256": plan["old_sha256"],
                "source_sha256": plan["sha256"], "selected_sections": plan["selected_sections"]})
            text = transition["filtered_text"]
        role = (dependency_scopes or {}).get(name)
        if role:
            require(set(role) == {"schema_version", "source_sha256", "dependency_only_sections"}
                and role["schema_version"] == 1 and role["source_sha256"] == sha(text), "Dependency role binding differs")
            current_lines = text.splitlines(keepends=True)
            for row in role["dependency_only_sections"]:
                path = row["original_path"]
                require(path not in selected and path in origin, "Dependency role is repeated or unknown")
                require(sha("".join(current_lines[row["start_line"] - 1:row["end_line"]])) == row["sha256"], "Dependency role coordinates differ")
                require(origin[path]["sha256"] == row["sha256"] and origin[path]["contracts"] == row["contracts"], "Dependency context changed")
                selected[path] = origin[path]
        original_sections[name] = list(selected.values())
        chains[name] = {"frozen_source_sha256": source["sha256"], "filtered_source_sha256": sha(text), "transitions": records}
    blocks = {b["id"]: b for b in result["report_blocks"]}
    excluded_blocks = {}
    for block in blocks.values():
        name = block.get("source")
        if name not in original_sections:
            continue
        match = re.fullmatch(re.escape(name) + r"#(\d+)-(\d+)", block.get("source_mapping", ""))
        require(match is not None, "Missing frozen block span")
        start, end = map(int, match.groups())
        for section in original_sections[name]:
            if section["start_line"] <= start <= end <= section["end_line"]:
                require(block.get("contract", "").split("::")[-1] in section["contracts"], "Frozen block contract differs")
                excluded_blocks[block["id"]] = section
    out = deepcopy(result)
    newly_excluded = []
    for finding in out["findings"]:
        ids = {e["block_id"] for e in finding["evidence"]}
        require(ids <= blocks.keys(), "Unknown report block")
        overlap = ids & excluded_blocks.keys()
        if not overlap or finding["status"] == "out_of_scope":
            continue
        require(overlap == ids, "Mixed production/test finding requires an explicit split")
        require(finding["status"] not in {"known_tp", "extra_tp"} and not finding.get("human_review") and not finding.get("reference_ids"), "Scope exclusion conflicts with GT or a human verdict")
        newly_excluded.append({"finding_id": finding["id"], "previous_status": finding["status"],
            "report_block_ids": sorted(ids), "original_sections": sorted({excluded_blocks[b]["original_path"] for b in ids})})
        finding.update(in_scope=False, status="out_of_scope", verdict_label="检测范围外：测试辅助或Mock",
            scope_review={"policy_id": POLICY, "basis": "user-authorized source scope exclusion",
                "reason": "原报告根因完全位于用户确认剔除的测试段，不计TP/FP/FN。"})
    previous = deepcopy(result.get("source_scope_projection"))
    excluded = deepcopy(previous.get("excluded_findings", [])) if previous else []
    excluded.extend(newly_excluded)
    ids = {f["finding_id"] for f in newly_excluded}
    removed_errors = [e for e in out.get("errors", []) if e.get("finding_id") in ids]
    out["errors"] = [e for e in out.get("errors", []) if e.get("finding_id") not in ids]
    out["source_scope_projection"] = {"policy_id": POLICY, "source_chains": chains,
        "dependency_only_scopes": deepcopy(dependency_scopes or {}),
        "excluded_report_blocks": sorted(excluded_blocks), "excluded_findings": excluded,
        "newly_excluded_findings": newly_excluded, "parent_source_scope_projection": previous,
        "historical_excluded_errors": removed_errors, "new_model_calls": 0,
        "clean_input_detection_rerun": False, "frozen_source_and_evidence_coordinates_preserved": True}
    out["summary"] = binary.summarize(out) if ids else deepcopy(result["summary"])
    out["summary"]["source_scope_excluded_findings"] = len(excluded)
    for name in ["known_tp", "known_fn", "known_reference_total"]:
        require(out["summary"][name] == result["summary"][name], "Known GT metrics changed")
    return out
