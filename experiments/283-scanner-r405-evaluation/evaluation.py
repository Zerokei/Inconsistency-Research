"""Freeze reference identities and review saved Scanner reports locally."""

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "datasets"
MANIFEST = HERE / "manifest.json"
EXPANSION = ROOT / "experiments/280-public-overgrant-expansion"
INVENTORY = HERE / "evaluation-roots.json"
DIRECT_INPUTS = HERE / "formal-inputs.json"
FORMAL_CONTEXT = HERE / "formal-context-review.json"
PENDING_AUDIT = HERE / "pending-input-audit.json"
COHORTS = ("test_cases", "pending_review")
SCOPES = {
    "registered": {"paper", "registered_outside_paper"},
    "paper": {"paper"},
    "pending_window": {"window"},
    "pending_old_window": {"old_window"},
}
ANCHOR_ROLES = {"entry_point", "root_cause"}
COVERED_REFERENCES = {"production_source", "production_inherited_source"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def pretty(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def digest(raw):
    return sha256(raw).hexdigest()


def relative(path):
    return path.relative_to(ROOT).as_posix()


@lru_cache(maxsize=None)
def source_identity(path):
    data = path.read_bytes()
    return digest(data), len(data.splitlines())


def inputs_record(path, raw):
    return {"path": relative(path), "sha256": digest(raw)}


def case_reference(case, registry_row):
    directory = ROOT / case["directory"]
    case_path = directory / "description/case.json"
    case_raw = case_path.read_bytes()
    meta = json.loads(case_raw)
    reference_path = case_path.parent / meta["evaluation_reference"]["details"]
    reference_raw = reference_path.read_bytes()
    ref_hash = digest(reference_raw)
    official_hash, = (a["sha256"] for a in registry_row["assets"]
                      if a["path"].endswith("/description/assets/evaluation-reference.json"))
    require(ref_hash == official_hash, f"参考指纹不符 {reference_path}")
    if registry_row["directory"] == case["directory"]:
        require(digest(case_raw) == registry_row["case_json_sha256"], f"案例元数据指纹不符 {case_path}")
    case_id = case["case_id"]
    require(case_id == meta["case_id"], f"案例身份不符 {case_path}")
    ref = json.loads(reference_raw)
    require(meta["evaluation_reference"]["judge"] == [
        {"id": f["id"], "description": f["description"]} for f in ref["findings"]
    ], f"详情与索引不符 {reference_path}")
    registered = {Path(s["path"]).relative_to(registry_row["directory"]).as_posix(): s
                  for s in registry_row["source_files"]}
    findings = {}
    for item in ref["findings"]:
        finding = f"{case_id}/{item['id']}"
        require(finding not in findings, f"finding 重复 {finding}")
        sources = {s["path"]: s["sha256"] for s in item["source_scope"]["files"]}
        for path, sha in sources.items():
            require(registered[path]["sha256"] == sha == source_identity(directory / path)[0],
                    f"参考源码指纹不符 {finding} {path}")
        locations = []
        for loc in item["locations"]:
            path = loc["path"]
            require(1 <= loc["start_line"] <= loc["end_line"] <= source_identity(directory / path)[1],
                    f"参考行区间不符 {finding} {path}")
            locations.append({**loc, "sha256": sources[path]})
        publications = [
            {k: e[k] for k in ("id", "kind", "path", "sha256", "origin_url",
                               "start_line", "end_line", "supports") if k in e}
            for e in item["evidence"] if e["kind"] != "source"
        ]
        findings[finding] = {
            "description": item["description"],
            "locations": locations,
            "qualifications": item.get("qualifications", []),
            "deployment": item["source_scope"]["deployment"],
            "references": publications,
            "review_status": item["review"]["status"],
            "has_primary_location": any(loc["role"] in ANCHOR_ROLES for loc in locations),
        }
    return {
        "project": meta["project"],
        "directory": case["directory"],
        "primary_url": meta.get("source_url"),
        "case_metadata": inputs_record(case_path, case_raw),
        "reference": {**inputs_record(reference_path, reference_raw), "revision": ref["revision"]},
        "registered_sources": {path: spec["sha256"] for path, spec in registered.items()},
        "findings": findings,
    }


def build_inventory():
    transfer_path = ROOT / "misc/dataset-workbench/review-intake-runs/20261202-exp280/receipt.json"
    transfer = read(transfer_path)
    registry_path = DATA / "manifest.json"
    pending_path = DATA / "pending_review/manifest.json"
    paper_path = DATA / "cohorts/overgrant-r257.json"
    old_path = ROOT / transfer["registry_before_snapshot"]
    admitted_path = EXPANSION / "admitted-roots.json"
    supplement_path = EXPANSION / "old-window-supplement.json"
    index_path = DATA / "scanner_inputs/r405/index.json"
    paths = (registry_path, pending_path, paper_path, old_path, admitted_path, supplement_path,
             transfer_path, index_path)
    inputs = {path: path.read_bytes() for path in paths}
    registry, pending, paper = (json.loads(inputs[path]) for path in paths[:3])
    require(registry["registry_version"] == pending["registry_version_at_transfer"] == 405,
            "正式与待审登记版本须为 r405")
    old_raw = gzip.decompress(inputs[old_path])
    require(digest(old_raw) == transfer["registry_before_sha256"], "r404 转存前登记指纹不符")
    require(digest(inputs[pending_path]) == transfer["pending_manifest_sha256"], "待审转存指纹不符")
    old_cases = {row["case_id"]: row for row in json.loads(old_raw)["cases"]}
    admitted = {r["root_id"]: r for r in json.loads(inputs[admitted_path])["entries"]}
    supplement = json.loads(inputs[supplement_path])
    old_review_path = ROOT / supplement["review"]
    inputs[old_review_path] = old_review_path.read_bytes()
    old_review = json.loads(inputs[old_review_path])

    cases = {cohort: {} for cohort in COHORTS}
    for row in registry["cases"]:
        if row["status"] == "classified":
            cases["test_cases"][row["case_id"]] = case_reference(row, row)
    roots = {}
    for key, scope in (("included", "paper"), ("excluded_roots", "registered_outside_paper")):
        for root_id, row in paper[key].items():
            roots[root_id] = {"cohort": "test_cases", "scope": scope,
                              **{k: row[k] for k in ("findings", "reason", "rationale") if k in row}}
    for case in pending["cases"]:
        case_id = case["case_id"]
        cases["pending_review"][case_id] = case_reference(case, old_cases[case_id])
        for finding in case["findings"]:
            root_id = finding["root_id"]
            require(root_id not in roots, f"根因重复 {root_id}")
            row = admitted.pop(root_id) if finding["scope"] == "window" else supplement
            require(row["root_id"] == root_id, f"待审根因身份不符 {root_id}")
            roots[root_id] = {
                "cohort": "pending_review", "scope": "window" if row is not supplement else "old_window",
                "findings": row.get("finding_ids", [root_id]),
                "pending_review_status": finding["review_status"],
                "source_ids": finding["source_ids"],
                "family_hints": row["family_mapping"],
                "authorization": row.get("authorization"),
                "publications": row.get("publications", old_review["primary_sources"]),
            }
    require(not admitted, f"待审清单缺根因 {sorted(admitted)}")
    for cohort, count in (("test_cases", 118), ("pending_review", 147)):
        require(len(cases[cohort]) == count, f"案例数不符 {cohort}")
        aliases = [f for row in roots.values() if row["cohort"] == cohort for f in row["findings"]]
        refs = [f for row in cases[cohort].values() for f in row["findings"]]
        require(Counter(aliases) == Counter(refs), f"根因归并与完整 finding 清单不符 {cohort}")
    scopes = Counter(r["scope"] for r in roots.values())
    require(scopes == {"paper": 157, "registered_outside_paper": 17, "window": 147, "old_window": 1},
            f"根因分母不符 {scopes}")
    return {"schema": "scanner-evaluation-roots/v1", "registry_version": 405,
            "purpose": "本地后评估。待人工复核候选保留其原准入状态。",
            "inputs": [inputs_record(path, raw) for path, raw in inputs.items()],
            "scopes": dict(scopes), "roots": roots, "cases": cases}


def expected_input(job, cohort, case_id, package_index, direct_inputs):
    fixtures = []
    if "package" in job:
        key = job["package"]
        path = DATA / "scanner_inputs/r405" / key
        require(path.parent == DATA / "scanner_inputs/r405" / cohort / case_id, f"包身份不符 {key}")
        raw = path.read_bytes()
        entry = package_index[key]
        require(entry["status"] == "ready" and digest(raw) == entry["descriptor_sha256"],
                f"包未就绪或指纹不符 {key}")
        descriptor = json.loads(raw)
        scope, sources = descriptor["config"], descriptor["sources"]
    else:
        require(cohort == "test_cases", f"待审案例未登记直接输入 {case_id}")
        descriptor = direct_inputs["cases"][case_id]["direct"][job["direct"]]
        scope = descriptor["scope"]
        sources = {row["unit"]: row["sha256"] for row in descriptor["sources"]}
        registered_fixture = descriptor.get("fixture")
        if registered_fixture:
            raw = (ROOT / registered_fixture["path"]).read_bytes()
            require(digest(raw) == registered_fixture["sha256"], f"合成实例指纹不符 {case_id}")
            fixture = json.loads(raw)
            unit, = (name for name, sha in sources.items() if sha == fixture["source_sha256"])
            projected = {key: fixture[key] for key in ("kind", "source_sha256", "instances", "lookup")}
            fixtures.append(digest(canonical({**projected, "source_unit": unit})))
    production = set(scope["production"])
    return ({(path, sha, "production" if path in production else "dependency")
             for path, sha in sources.items()}, digest(canonical(scope)), fixtures)


def local_overlaps(item, case):
    by_digest = defaultdict(list)
    spans = list(item.get("entry_locations", []))
    for citation in item.get("citations", []):
        if citation["resolution"] == "resolved":
            spans.extend(citation["locations"])
    for span in spans:
        by_digest[span["sha256"]].append(span)
    overlaps = {}
    for finding_id, data in case["findings"].items():
        roles = set()
        for location in data["locations"]:
            for span in by_digest[location["sha256"]]:
                if span["start_line"] <= location["end_line"] and location["start_line"] <= span["end_line"]:
                    roles.add(location["role"])
        if roles:
            overlaps[finding_id] = sorted(roles, key=lambda role: (role not in ANCHOR_ROLES, role))
    return overlaps


def load_job(path, expected, detectors, program, case):
    result = {"report": relative(path) if path.is_relative_to(ROOT) else str(path),
              "status": "report_missing", "alerts": []}
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return result
    result["report_sha256"] = digest(raw)
    try:
        report = json.loads(raw)
        stages = report["detectors"]
        require(report["schema"] == "scanner-run/v2", "Scanner 报告格式不符")
        require((report["version"], report["implementation_sha256"]) == program, "Scanner 实现指纹不符")
        source_scope, config_sha256, fixtures = expected
        settings = report["run_config"]
        require(digest(canonical(settings)) == report["run_config_sha256"], "运行配置指纹不符")
        require(set(stages) == set(settings["detectors"]), "报告与运行配置的 Detector 不一致")
        require(report["config_sha256"] == settings["input_config_sha256"] == config_sha256,
                "报告范围配置与冻结输入不符")
        require(report["fixture_sha256"] == settings["fixture_sha256"] == fixtures,
                "报告实例上下文与冻结输入不符")
        sources = {(s["path"], s["sha256"], s["role"]) for s in report["sources"]}
        require(sources == source_scope and len(sources) == len(report["sources"]) > 0,
                "报告源码与冻结输入范围不符")
        input_sha256 = digest(canonical([report["implementation_sha256"], report["run_config_sha256"],
                                         report["compiler"], sorted(sources)]))
        partial = {}
        counts = {}
        alerts = []
        for detector in detectors:
            stage = stages.get(detector)
            if stage is None:
                partial[detector] = {"status": "detector_missing"}
                continue
            items = stage["items"]
            confirmed = [i for i, item in enumerate(items) if item["status"] == "confirmed"]
            counts[detector] = dict(Counter(item["status"] for item in items))
            require(stage["findings"] == len(confirmed) and stage["statuses"] == counts[detector],
                    f"{detector} 的汇总与原始项不符")
            if stage["status"] != "complete":
                partial[detector] = {k: stage[k] for k in (
                    "status", "frontend_status", "analysis_status", "review_status",
                    "citation_gaps", "issues", "statuses",
                )}
            else:
                require(stage["analysis_status"] == "complete" and not stage["citation_gaps"] and
                        stage["review_status"] in {"complete", "not_required"},
                        f"{detector} 的阶段字段互相冲突")
            for i in confirmed:
                item = items[i]
                key = [result["report"], detector, i, digest(canonical(item))]
                alerts.append({
                    "id": digest(canonical(key)),
                    "detector": detector, "item_index": i,
                    "input_sha256": input_sha256,
                    **{k: item.get(k) for k in ("contract", "entry", "path", "line", "review_task_id",
                                                "review_completion", "entry_locations", "citations", "answer")},
                    "location_hints": local_overlaps(item, case),
                })
        mode = settings["mode"]
    except (KeyError, TypeError, ValueError) as exc:
        return {**result, "status": "invalid_report", "error": str(exc)}
    complete = mode in {"live", "offline"} and not partial
    return {**result, "status": "complete" if complete else "incomplete",
            "mode": mode, "incomplete_detectors": partial, "alerts": alerts,
            "detector_item_statuses": counts, "diagnostic_count": len(report.get("diagnostics", []))}


def reference_coverage(case, planned_sources, inherited_note):
    roles = defaultdict(set)
    for _, sha, role in planned_sources:
        roles[sha].add(role)
    results = {}
    for ref, data in case["findings"].items():
        anchors = [loc for loc in data["locations"] if loc["role"] in ANCHOR_ROLES]
        sources = {role for loc in anchors for role in roles[loc["sha256"]]}
        if not anchors:
            state = "no_primary_location"
        elif "production" in sources:
            state = "production_source"
        elif "dependency" in sources and inherited_note:
            state = "production_inherited_source"
        elif "dependency" in sources:
            state = "dependency_source_only"
        else:
            state = "primary_source_absent"
        results[ref] = state
    return results


def assess_runs(inventory, plan, direct, formal_context, pending_audit, program, runs):
    planned = plan["cases"]
    detectors = plan["detectors"]
    require(detectors and len(set(detectors)) == len(detectors), "Detector 计划为空或重复")
    require(inventory["registry_version"] == plan["registry_version"] == direct["registry_version"],
            "扫描计划、直接输入和后评估标准使用不同登记版本")
    require(formal_context["registry_version"] == pending_audit["registry_version"] == inventory["registry_version"],
            "逐案输入复核使用不同登记版本")
    contexts = formal_context["cases"]
    pending_details = pending_audit["reference_coverage"]["scope_details"]
    inherited = pending_details["inherited_parent_declarations"]
    registry_index = DATA / "scanner_inputs/r405/index.json"
    expected_hash, = (r["sha256"] for r in inventory["inputs"] if r["path"] == relative(registry_index))
    registry_hash, = (r["sha256"] for r in inventory["inputs"] if r["path"] == "datasets/manifest.json")
    require(direct["registry_sha256"] == registry_hash and direct["sidecar_index_sha256"] == expected_hash,
            "直接输入与登记或补源指纹不符")
    index_raw = registry_index.read_bytes()
    require(digest(index_raw) == expected_hash, "Scanner 包索引与评估冻结指纹不符")
    index = json.loads(index_raw)["packages"]
    result = {cohort: {} for cohort in COHORTS}
    for cohort, cases in inventory["cases"].items():
        require(cases.keys() == planned[cohort].keys(), f"扫描计划和根因清单的案例不同 {cohort}")
        for case_id, case in cases.items():
            spec = planned[cohort][case_id]
            jobs = {}
            planned_sources = set()
            for job in spec["jobs"]:
                job_id = job["id"]
                require(job_id not in jobs and re.fullmatch(r"[A-Za-z0-9_.-]+", job_id)
                        and job_id not in {".", ".."}, f"扫描计划 job ID 非法或重复 {case_id}/{job_id}")
                expected = expected_input(job, cohort, case_id, index, direct)
                planned_sources.update(expected[0])
                path = runs / cohort / case_id / job_id / "report.json"
                jobs[job_id] = load_job(path, expected, detectors, program, case)
            gaps = spec.get("gaps", [])
            context = contexts.get(case_id) if cohort == "test_cases" else None
            if context:
                require(gaps and all(f"{case_id}/{ref}" in case["findings"] for ref in context["findings"]),
                        f"正式输入复核与计划或 finding 不匹配 {case_id}")
            reports_complete = bool(jobs) and all(j["status"] == "complete" for j in jobs.values())
            complete = reports_complete and not gaps
            alert_count = sum(len(j["alerts"]) for j in jobs.values())
            status = ("complete_with_alerts" if alert_count else "complete_zero_alerts") if complete else (
                "incomplete_with_alerts" if alert_count else "incomplete_zero_observed_alerts")
            inherited_note = inherited.get(case_id) if cohort == "pending_review" else None
            result[cohort][case_id] = {"status": status, "stage_complete": complete,
                                       "reports_complete": reports_complete, "alerts": alert_count,
                                       "gaps": gaps, "jobs": jobs, "root_context_review": context,
                                       "production_inheritance_review": inherited_note,
                                       "reference_coverage": reference_coverage(case, planned_sources, inherited_note)}
    return result


def finding_incomplete(case_run, finding, open_alerts):
    if not case_run["reports_complete"] or open_alerts:
        return True
    if not case_run["gaps"]:
        return False
    review = case_run["root_context_review"]
    if review is None:
        return True
    return review["effect"] != "supporting_context" and finding in review["findings"]


def duplicate_judgment(decision, alert_id, alerts, judgments, root_to_case):
    original_id = decision["duplicate_of"]
    cohort, case_id, alert = alerts[alert_id]
    other_cohort, _, original = alerts[original_id]
    original_decision = judgments[original_id]
    fields = ("input_sha256", "detector", "review_task_id", "contract", "entry", "path", "line",
              "entry_locations", "citations", "answer")
    require(cohort == other_cohort and alert["review_task_id"] and original_id != alert_id
            and "duplicate_of" not in original_decision and all(alert[k] == original[k] for k in fields),
            f"重复报警的输入、路径或答复不等价 {alert_id}")
    case_roots = set(decision["case_root_ids"])
    original_cases = {c["id"] for c in original_decision["claims"] if c["outcome"] == "root"}
    eligible = {root_id for root_id in original_cases if case_id in root_to_case[root_id]}
    require(case_roots == eligible, f"重复报警的本案根因裁决不符 {alert_id}")
    require(not any(c.get("sibling_root") and case_id in root_to_case[c["sibling_root"]]
                    for c in original_decision["claims"]), f"重复报警包含本案登记项，须独立裁决 {alert_id}")
    return {**original_decision, "claims": [
        claim for claim in original_decision["claims"] if claim["outcome"] != "root" or claim["id"] in case_roots
    ]}


def score(inventory, runs, judgments):
    touched_roots = defaultdict(list)
    unique_fp = defaultdict(set)
    other = defaultdict(set)
    sibling = defaultdict(set)
    open_root_matches = Counter()
    open_precision = Counter()
    duplicates = defaultdict(dict)
    alerts = {}
    root_to_case = {
        root_id: {(ref.rsplit("/", 1)[0]) for ref in row["findings"]}
        for root_id, row in inventory["roots"].items()
    }
    for cohort, cases in runs.items():
        for case_id, data in cases.items():
            for job in data["jobs"].values():
                for alert in job["alerts"]:
                    alert_id = alert["id"]
                    require(alert_id not in alerts, f"报警身份重复 {alert_id}")
                    alerts[alert_id] = cohort, case_id, alert
    require(judgments.keys() <= alerts.keys(), "裁决引用过期或不存在的报告")
    for alert_id, (cohort, case_id, _) in alerts.items():
        decision = judgments.get(alert_id)
        if decision is None:
            open_root_matches[cohort, case_id] += 1
            open_precision[cohort, case_id] += 1
            continue
        duplicate = "duplicate_of" in decision
        if duplicate:
            duplicates[cohort, case_id][alert_id] = decision["case_root_ids"]
            decision = duplicate_judgment(decision, alert_id, alerts, judgments, root_to_case)
        complete = decision["complete"]
        root_matching_complete = decision.get("root_matching_complete", complete)
        require(isinstance(complete, bool) and isinstance(root_matching_complete, bool)
                and (not complete or root_matching_complete), f"报警裁决状态不符 {alert_id}")
        claims = decision["claims"]
        require(isinstance(claims, list) and (claims or not complete or duplicate),
                f"完成的裁决须给出至少一个主张 {alert_id}")
        open_root_matches[cohort, case_id] += int(not root_matching_complete)
        open_precision[cohort, case_id] += int(not complete)
        for claim in claims:
            kind = claim["outcome"]
            sibling_root = claim.get("sibling_root")
            identity = claim.get("id", sibling_root)
            require(bool(identity and claim["basis"].strip()), f"裁决缺身份或证据 {alert_id}")
            require(sibling_root is None or kind == "other", f"仅 Other 裁决可关联兄弟案例 {alert_id}")
            if kind == "root":
                row = inventory["roots"][identity]
                require(row["cohort"] == cohort and case_id in root_to_case[identity],
                        f"裁决不属于当前正式/待审案例 {alert_id} {identity}")
                touched_roots[identity].append(alert_id)
            elif kind == "fp":
                unique_fp[cohort, case_id].add(identity)
            elif kind == "other":
                if sibling_root is None:
                    other[cohort, case_id].add(identity)
                else:
                    row = inventory["roots"][sibling_root]
                    project = inventory["cases"][cohort][case_id]["project"]
                    require(row["cohort"] == cohort and case_id not in root_to_case[sibling_root]
                            and any(inventory["cases"][cohort][other_case]["project"] == project
                                    for other_case in root_to_case[sibling_root]),
                            f"兄弟根因不是同项目同队列的另一案例 {alert_id} {sibling_root}")
                    sibling[cohort, case_id].add(sibling_root)
            else:
                raise ValueError(f"未知裁决 {kind} {alert_id}")
    roots = {}
    for root_id, row in inventory["roots"].items():
        cohort = row["cohort"]
        coverage_gaps = {
            ref: coverage for ref in row["findings"]
            if (coverage := runs[cohort][ref.rsplit("/", 1)[0]]["reference_coverage"][ref]) not in COVERED_REFERENCES
        }
        unresolved = []
        for ref in row["findings"]:
            case, finding = ref.rsplit("/", 1)
            if finding_incomplete(runs[cohort][case], finding, open_root_matches[cohort, case]):
                unresolved.append(case)
        matched = sorted(set(touched_roots[root_id]))
        status = "matched" if matched else "unresolved" if unresolved or coverage_gaps else "unmatched"
        roots[root_id] = {"scope": row["scope"], "status": status, "matched_alerts": matched,
                          "cases_pending": sorted(set(unresolved)), "reference_coverage_gaps": coverage_gaps}

    stats = {}
    for key, scopes in SCOPES.items():
        members = {root_id for root_id, row in roots.items() if row["scope"] in scopes}
        others_in_same_cases = set()
        cohort = "pending_review" if key.startswith("pending_") else "test_cases"
        cases = {case for r in members for case in root_to_case[r]}
        for root_id, alerts in touched_roots.items():
            row = inventory["roots"][root_id]
            if alerts and root_id not in members and row["cohort"] == cohort and root_to_case[root_id] & cases:
                others_in_same_cases.add(root_id)
        fp = set().union(*(unique_fp[cohort, case] for case in cases))
        extra = set().union(*(other[cohort, case] for case in cases))
        sibling_ids = set().union(*(sibling[cohort, case] for case in cases))
        counts = Counter(roots[r]["status"] for r in members)
        tp, fn, unresolved = (counts[k] for k in ("matched", "unmatched", "unresolved"))
        open_matches = sum(open_root_matches[cohort, case] for case in cases)
        open_alerts = sum(open_precision[cohort, case] for case in cases)
        completed_cases = sum(runs[cohort][case]["stage_complete"] for case in cases)
        report_complete_cases = sum(runs[cohort][case]["reports_complete"] for case in cases)
        finalized = not open_alerts and not unresolved and report_complete_cases == len(cases)
        totals = {
            "root_count": len(members), "cases": len(cases), "completed_cases": completed_cases,
            "report_complete_cases": report_complete_cases,
            "observed_alert_records": sum(runs[cohort][case]["alerts"] for case in cases),
            "duplicate_alert_records": sum(len(duplicates[cohort, case]) for case in cases),
            "duplicate_records_matching_local_gt": sum(
                sum(bool(ids) for ids in duplicates[cohort, case].values()) for case in cases),
            "root_matching_pending_alerts": open_matches, "precision_pending_alerts": open_alerts,
            "unresolved_roots": unresolved, "fully_measured": finalized,
            "confirmed_other_ids": sorted(extra | sibling_ids),
            "other_without_registered_root_ids": sorted(extra),
            "other_registered_sibling_root_ids": sorted(sibling_ids),
        }
        if cohort == "test_cases":
            totals.update(TP=tp, FN=fn, FP=len(fp), fp_groups=sorted(fp), other_gt_ids=sorted(others_in_same_cases),
                          precision=[tp, tp + len(fp)] if finalized and tp + len(fp) else None,
                          recall=[tp, len(members)] if not unresolved else None)
        else:
            totals.update(candidate_matched=tp, candidate_unmatched=fn, claims_refuted=len(fp))
        stats[key] = totals
    execution = {}
    for cohort, cases in runs.items():
        jobs = [job for case in cases.values() for job in case["jobs"].values()]
        item_statuses = Counter()
        for job in jobs:
            for counts in job.get("detector_item_statuses", {}).values():
                item_statuses.update(counts)
        execution[cohort] = {"case_statuses": dict(Counter(c["status"] for c in cases.values())),
                             "job_statuses": dict(Counter(j["status"] for j in jobs)),
                             "item_statuses": dict(item_statuses)}
    return {"statistics": stats, "execution": execution, "roots": roots}


def review_view(inventory, runs, cohort_filter, case_filter, alerts_only):
    output = []
    roots_by_case = defaultdict(dict)
    for root_id, row in inventory["roots"].items():
        for ref in row["findings"]:
            roots_by_case[row["cohort"], ref.rsplit("/", 1)[0]][ref] = {
                "root_id": root_id, "scope": row["scope"],
            }
    for cohort, cases in runs.items():
        for case_id, run in cases.items():
            if ((cohort_filter and cohort != cohort_filter) or
                    (case_filter and case_id not in case_filter) or (alerts_only and not run["alerts"])):
                continue
            case = inventory["cases"][cohort][case_id]
            output.append({"cohort": cohort, "case_id": case_id, "project": case["project"],
                           "reference": case["reference"], "roots": {
                               ref: {**roots_by_case[cohort, case_id][ref], **finding}
                               for ref, finding in case["findings"].items()},
                           **run})
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("freeze")
    commands.add_parser("verify")
    for command in ("review", "score"):
        sub = commands.add_parser(command)
        sub.add_argument("--plan", type=Path, default=HERE / "plan.json")
        sub.add_argument("--runs", type=Path, default=HERE / "runs")
        sub.add_argument("--output", type=Path)
        if command == "review":
            sub.add_argument("--cohort", choices=COHORTS)
            sub.add_argument("--case", action="append")
            sub.add_argument("--alerts-only", action="store_true", help="只列含确认报警的案例")
        else:
            sub.add_argument("--judgments", type=Path, help=(
                'JSON 按报警 ID 索引 {complete, claims:[{outcome,id,basis}]}；'
                '可用 root_matching_complete:true 标记根因匹配已定而独立报警仍待核；'
                '等价重复可写 {duplicate_of, case_root_ids}；'
                'root 匹配本案登记根因，fp 为误报，other 为独立证实的其他根因并可通过 sibling_root 关联兄弟案例'))
    args = parser.parse_args()
    if args.command in {"freeze", "verify"}:
        inventory = build_inventory()
        if args.command == "freeze" and not INVENTORY.exists():
            with INVENTORY.open("x") as handle:
                handle.write(pretty(inventory))
        require(read(INVENTORY) == inventory, f"冻结清单内容不符 {INVENTORY}")
        print(pretty(inventory["scopes"]), end="")
        return
    inventory = read(INVENTORY)
    manifest = read(MANIFEST)
    program = manifest["scanner"], manifest["scanner_implementation_sha256"]
    assessed = assess_runs(inventory, read(args.plan), read(DIRECT_INPUTS), read(FORMAL_CONTEXT),
                           read(PENDING_AUDIT), program, args.runs.resolve())
    if args.command == "review":
        output = review_view(inventory, assessed, args.cohort, args.case, args.alerts_only)
    else:
        output = score(inventory, assessed, read(args.judgments) if args.judgments else {})
        provenance = (MANIFEST, INVENTORY, args.plan.resolve(), DIRECT_INPUTS, FORMAL_CONTEXT, PENDING_AUDIT)
        if args.judgments:
            provenance = (*provenance, args.judgments.resolve())
        output["inputs"] = [
            {"path": relative(path) if path.is_relative_to(ROOT) else str(path),
             "sha256": digest(path.read_bytes())}
            for path in provenance
        ]
        output["scanner_implementation_sha256"] = program[1]
    if args.output:
        args.output.write_text(pretty(output))
    else:
        print(pretty(output), end="")


if __name__ == "__main__":
    main()
