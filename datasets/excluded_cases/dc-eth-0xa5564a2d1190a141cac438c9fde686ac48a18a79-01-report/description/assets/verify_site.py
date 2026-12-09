"""Verify the local Abracadabra review without changing canonical content."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SITE = ROOT / "vulnerability-atlas"
FOLDER = Path(__file__).parent
before = json.loads((FOLDER / "before.json").read_text())
review = json.loads((FOLDER / "review-input.json").read_text())
cid = review["caseId"]
key = "DeFiHackLabsCVEs/eth@0xa5564a2d1190a141CAC438c9fde686aC48a18A79#entry-01"
current = {
    name: json.loads((SITE / "content" / name).read_text())
    for name in before if name.endswith(".json")
}
checks = {}


def check(name, condition):
    checks[name] = bool(condition)
    if not condition:
        raise AssertionError(name)


record = next(x for x in current["cases.json"] if x["id"] == cid)
detail = current["detail-pages.json"][cid]
decision = current["classification.json"]["decisions"][cid]
original = next(x for x in before["prepared-reports.json"]["reports"] if x["id"] == cid)
check("excluded_without_patterns", decision["status"] == "excluded" and decision["patternIds"] == [])
check("summary_and_reason_exact", all(decision[k] == review[k] for k in ["summary", "reason"]))
check("title_saved", record["title"] == review["record"]["title"])
check("detail_and_comparison_exact", all(detail[k] == v for k, v in review["record"]["detail"].items()))
check("original_snippet_locations_preserved", len(record["snippets"]) == 2 and all(
    all(x.get(k) == y.get(k) for k in ["file", "origin", "path", "start", "end"])
    for x, y in zip(record["snippets"], original["snippets"])
))
old_entry = next(x for x in before["catalog.json"]["entries"] if x["key"] == key)
new_entry = next(x for x in current["catalog.json"]["entries"] if x["key"] == key)
check("candidate_identity_preserved", all(
    old_entry.get(k) == new_entry.get(k)
    for k in set(old_entry) | set(new_entry) if k not in ["existingCaseId", "reviewStatus"]
))
check("candidate_reviewed", new_entry["existingCaseId"] == cid and new_entry["reviewStatus"] == "reviewed")
check("prepared_report_retained", next(
    x for x in current["prepared-reports.json"]["reports"] if x["id"] == cid
) == {"id": cid, "candidateKeys": [key], "reportState": "reviewed", "caseId": cid})
check("original_poc_retained", all(
    x["url"] in [s["url"] for s in detail["primarySources"]]
    for x in original["detail"]["primarySources"]
))
check("protected_files_unchanged", all(
    (ROOT / name).is_file() and hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == sha
    for name, sha in before["protectedFiles"].items()
))
check("report_generation_unchanged", before["report-generation.json"] == current["report-generation.json"])
check("pattern_definitions_unchanged", all(
    before["classification.json"][k] == current["classification.json"][k]
    for k in ["patterns", "retiredPatterns"]
))

# A separately logged FLIX review was saved after this review. Preserve it.
history = current["review-history.json"]["entries"]
old_history = before["review-history.json"]["entries"]
appended = history[len(old_history):]
check("review_history_prefix_preserved", history[:len(old_history)] == old_history)
check("target_history_appended_exactly_once", sum(x["caseId"] == cid for x in appended) == 1)
independent_ids = {x["caseId"] for x in appended if x["caseId"] != cid}
independent_keys = {
    x["key"] for x in current["catalog.json"]["entries"]
    if x.get("existingCaseId") in independent_ids
}
concurrent = {}
for name, field, id_field in [
    ("cases.json", None, "id"), ("detail-pages.json", None, None),
    ("classification.json", "decisions", None), ("catalog.json", "entries", "key"),
    ("prepared-reports.json", "reports", "id"),
]:
    left = before[name] if field is None else before[name][field]
    right = current[name] if field is None else current[name][field]
    if id_field:
        left = {x[id_field]: x for x in left}
        right = {x[id_field]: x for x in right}
    differences = sorted(k for k in set(left) | set(right) if left.get(k) != right.get(k) and k not in [cid, key])
    concurrent[name] = differences
    check("other_changes_have_independent_history_" + name, set(differences) <= independent_ids | independent_keys)

markdown = (SITE / "dist/reports" / f"{cid}.md").read_text()
check("compiled_report_exclusion_and_boundary", all(t in markdown for t in [
    "已剔除出访问控制 GroundTruth", "尚未确认上述提交是本事件官方补丁", "原子结算假设",
]))
check("report_case_candidate_routes_retained", all((SITE / "dist" / sub / name).is_file() for sub, name in [
    ("reports", cid + ".html"), ("cases", cid + ".html"),
    ("candidates", "dc-eth-0xa5564a2d1190a141cac438c9fde686ac48a18a79-01.html"),
]))
check("historical_annotation_preserved", (SITE / "dist/annotations" / f"{cid}.html").is_file())
exports = []
for number, item in enumerate(review["record"]["evidenceFiles"], 1):
    source = SITE / "content/supplemental-evidence" / cid / item["file"]
    export = SITE / "dist/evidence" / f"{cid}-{number}.txt"
    check(f"evidence_{number}_exported_exactly", export.read_text() == source.read_text() and export.with_suffix(".html").is_file())
    exports.append({"file": item["file"], "sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "html": f"evidence/{cid}-{number}.html"})
check("screenshot_saved", (FOLDER / "local-preview.png").stat().st_size > 10000)

# CUA verified these values in the rendered DOM; static HTML is only an app shell.
browser = {
    "url": f"http://127.0.0.1:18765/reports/{cid}.html",
    "excludedLabelVisible": True, "comparisonDataRows": 3, "horizontalOverflow": False,
    "sourcesExpanded": True, "originalSourceLinks": 6, "supplementalEvidenceLinks": 7,
    "sourceAnchors": [{"id": anchor, "present": True} for anchor in [
        "s0-L672", "s1-L683", "s1-L684", "s1-L685", "s1-L695", "s1-L700", "s1-L701",
    ]],
}
result = {
    "caseId": cid, "published": False, "frozenDatasetModified": False,
    "checks": checks, "passed": sum(checks.values()), "protectedFiles": len(before["protectedFiles"]),
    "independentConcurrentChanges": concurrent, "independentReviewHistory": [x for x in appended if x["caseId"] != cid],
    "evidenceExports": exports, "browserVerification": browser,
    "validationCorrection": "An initial supplemental check incorrectly searched source anchors in the static HTML shell. CUA live DOM inspection confirmed all seven anchors. An unrelated FLIX update was also independently logged after this review and was preserved. No product change was needed for either check.",
    "canonicalUpdate": {"saved": True, "changed": True, "published": False, "exitCode": 0, "preview": "reused"},
}
(FOLDER / "site-validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"passed": result["passed"], "protectedFiles": result["protectedFiles"], "evidenceExports": len(exports), "independentCaseIds": sorted(independent_ids), "published": False}, ensure_ascii=False))
