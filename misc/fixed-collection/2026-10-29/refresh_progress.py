"""Refresh this collection run's derived progress and audit protected inputs."""

from collections import Counter
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def main() -> None:
    baseline = json.loads((HERE / "baseline.json").read_text())
    assignments = json.loads((HERE / "assignments.json").read_text())
    metadata_baseline = json.loads((HERE / "metadata_audit.json").read_text())["original_metadata_sha256"]
    concurrent = json.loads((HERE / "concurrent_change_audit.json").read_text())
    metadata_changes = []
    completed = {}
    for case_id in baseline["case_ids"]:
        metadata = json.loads((ROOT / "datasets/test_cases" / case_id / "description/case.json").read_text())
        fixed = metadata.get("fixed_version")
        if fixed:
            completed[case_id] = {"status": fixed["status"], "files": len(fixed["files"])}
        external_fields = concurrent["cases"][case_id]["metadata_fields"]
        for key, expected in external_fields.items():
            digest = hashlib.sha256(json.dumps(metadata.get(key), sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
            if digest != expected:
                metadata_changes.append("concurrent_metadata:" + case_id + ":" + key)
        original_fields = {key: value for key, value in metadata.items() if key != "fixed_version" and key not in external_fields}
        digest = hashlib.sha256(json.dumps(original_fields, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
        if digest != metadata_baseline[case_id]:
            metadata_changes.append("metadata:" + case_id)
    changed = [
        name for name, digest in baseline["protected_files"].items()
        if not (ROOT / name).is_file() or hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest
    ]
    protected_now = {str(path.relative_to(ROOT)) for path in (ROOT / "datasets/excluded_cases").rglob("*") if path.is_file()}
    protected_now.update(str(path.relative_to(ROOT)) for path in (ROOT / "datasets/test_cases").glob("*/buggy/**/*") if path.is_file())
    protected_now.add("datasets/ac_categories.json")
    changed.extend("added:" + path for path in sorted(protected_now - baseline["protected_files"].keys()))
    changed.extend(metadata_changes)
    before = json.loads((HERE / "manifest.before.json").read_text())
    current = json.loads((ROOT / "datasets/manifest.json").read_text())
    current_rows = {row["case_id"]: row for row in current["cases"]}
    if current.get("evaluation_references") != concurrent["manifest_evaluation_references"]:
        changed.append("concurrent_manifest:evaluation_references")
    for case_id, capture in concurrent["cases"].items():
        if current_rows.get(case_id, {}).get("evaluation_reference") != capture["manifest_evaluation_reference"]:
            changed.append("concurrent_manifest:" + case_id + ":evaluation_reference")
    if set(current_rows) != {row["case_id"] for row in before["cases"]}:
        changed.append("manifest:case_membership")
    for old in before["cases"]:
        new = current_rows.get(old["case_id"], {})
        for key in ("source_files", "snippets", "reviewed_snippets", "status", "pattern_ids", "ground_truth"):
            if old.get(key) != new.get(key):
                changed.append(f"manifest:{old['case_id']}:{key}")
    remaining = [case_id for case_id in assignments["dispatch_order"] if case_id not in completed]
    pending_sync = []
    for case_id in completed:
        row = current_rows[case_id]
        case_path = ROOT / "datasets/test_cases" / case_id / "description/case.json"
        digest = hashlib.sha256(case_path.read_bytes()).hexdigest()
        if row.get("fixed_version_status") != completed[case_id]["status"] or row.get("case_json_sha256") != digest:
            pending_sync.append(case_id)
    output = {
        "total": len(baseline["case_ids"]), "completed": len(completed),
        "by_status": dict(sorted(Counter(item["status"] for item in completed.values()).items())),
        "source_files": sum(item["files"] for item in completed.values()),
        "concurrent_reference_records_preserved": len(concurrent["cases"]),
        "protected_input_changes": changed,
        "pending_manifest_sync": pending_sync,
        "cases": completed, "remaining": remaining,
    }
    (HERE / "progress.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({key: value for key, value in output.items() if key not in {"cases", "remaining"}}, ensure_ascii=False))
    assigned = {row["case_id"] for row in assignments["assignments"] if row["dispatched"]}
    print("next undispatched:", [case_id for case_id in remaining if case_id not in assigned][:8])
    if changed:
        raise SystemExit("Protected input audit failed")


if __name__ == "__main__":
    main()
