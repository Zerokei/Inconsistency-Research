"""Verify the frozen public-source cohort, its registration chain and its separate historical supplement."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from catalog import HERE, read

ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
import evaluation_references


def digest(raw):
    return sha256(raw).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def file_group(directory):
    """Hash an ordered list of path + file SHA-256 pairs, relative to the experiment."""
    rows = [[p.relative_to(HERE).as_posix(), digest(p.read_bytes())]
            for p in sorted(directory.rglob("*")) if p.is_file()]
    return {"files": len(rows), "sha256": evaluation_references.digest(rows)}


def registry(snapshot):
    raw = gzip.decompress((ROOT / snapshot["path"]).read_bytes())
    require(digest(raw) == snapshot["sha256"], snapshot["path"])
    data = json.loads(raw)
    require(data["registry_version"] == snapshot["version"], snapshot["path"])
    return data


def verify_registrations(release, roots, supplement):
    frozen = {label: registry(snapshot) for label, snapshot in release["registries"].items()}
    snapshots = release["registries"]
    rows = {r["case_id"]: r for r in frozen["with_supplement"]["cases"]}
    case_ids = {label: {r["case_id"] for r in data["cases"]} for label, data in frozen.items()}
    receipt_paths = {entry["receipt"] for entry in roots}
    receipts = {path: read(ROOT / path) for path in receipt_paths | {supplement["receipt"]}}
    new_cases = {receipts[path]["case_id"] for path in receipt_paths}
    require(case_ids["window"] == case_ids["baseline"] | new_cases, "window registry membership")
    require(not case_ids["baseline"] & new_cases, "duplicate baseline case registration")
    supplemental_case = receipts[supplement["receipt"]]["case_id"]
    require(case_ids["with_supplement"] - case_ids["window"] == {supplemental_case}
            and case_ids["window"] <= case_ids["with_supplement"], "supplemental case identity")

    previous = snapshots["baseline"]
    additions = (ROOT / "misc/dataset-workbench/GT_ADDITIONS.md").read_text()
    review_counts = Counter()
    for path, rec in sorted(receipts.items(), key=lambda item: item[1]["registry_after"]):
        parent = gzip.decompress((ROOT / rec["registry_before_snapshot"]).read_bytes())
        require(digest(parent) == previous["sha256"] == rec["registry_before_sha256"], path)
        require(rec["registry_before"] == previous["version"] == rec["registry_after"] - 1, path)
        require(digest((ROOT / rec["decision"]).read_bytes()) == rec["decision_sha256"], rec["decision"])
        require(path.removeprefix("misc/dataset-workbench/") in additions, path + " in GT additions")
        row = rows[rec["case_id"]]
        for item in row["source_files"] + row["assets"]:
            require(digest((ROOT / item["path"]).read_bytes()) == item["sha256"], item["path"])
        metadata = ROOT / row["metadata_path"]
        require(digest(metadata.read_bytes()) == row["metadata_sha256"], str(metadata))
        ref = read(metadata.parent / read(metadata)["evaluation_reference"]["details"])
        require(evaluation_references.digest(ref) == rec["reference_sha256"] == row["evaluation_reference"]["sha256"], rec["case_id"])
        for finding in ref["findings"]:
            require(evaluation_references.content_hash(finding) == finding["review"]["reviewed_content_sha256"], rec["case_id"])
            review_counts[finding["review"]["status"]] += 1
        previous = {"version": rec["registry_after"], "sha256": rec["manifest_sha256"]}
        if previous["version"] == snapshots["window"]["version"]:
            require(previous["sha256"] == snapshots["window"]["sha256"], "final in-window registry")
    require(previous["version"] == snapshots["with_supplement"]["version"] and
            previous["sha256"] == snapshots["with_supplement"]["sha256"], "final registry after supplement")
    require(len(receipt_paths) == release["in_window_receipts"] and
            dict(review_counts) == release["registered_review_statuses_including_supplement"], "admission totals")


def verify_cohort(release, roots, supplement):
    ledger = read(HERE / "review-ledger.json")
    cohort = read(HERE / "expansion-cohort.json")
    baseline = read(ROOT / cohort["baseline_path"])["included"]
    new = {r["root_id"] for r in roots}
    common = {r["admission"]["paper_root"] for r in ledger if r["decision"] == "already_registered"}
    require(set(cohort["roots"]) == set(baseline) | new and not new & baseline.keys(), "combined population")
    for key, row in baseline.items():
        require(cohort["roots"][key]["finding_ids"] == row["findings"], key)
    require(set(cohort["in_window"]) == common | new and len(new) == len(roots), "in-window population")
    require(cohort["counts"] == release["cohort_counts"], "cohort counts")
    dates = read(HERE / "manifest.json")["dates"]
    by_id = {row["id"]: row for row in ledger}
    require(len(by_id) == len(ledger) == sum(release["source_decisions"].values()), "source identities")
    require(all(dates["start"] <= r["source_date"] < dates["end_exclusive"] for r in ledger), "window dates")
    require(dict(Counter(row["decision"] for row in ledger)) == release["source_decisions"], "source decisions")
    require(supplement["source_date"] < dates["start"] and not supplement["in_window"]
            and not supplement["in_combined_window_cohort"] and supplement["source_id"] not in by_id
            and supplement["root_id"] not in cohort["roots"], "historical supplement leaked into window")
    old_review = read(ROOT / supplement["review"])
    require(old_review["source_id"] == supplement["source_id"] and old_review["source_date"] == supplement["source_date"]
            and old_review["family_mapping"] == supplement["family_mapping"]
            and digest((ROOT / supplement["dossier"]).read_bytes()) == old_review["dossier_sha256"], "old-window review")
    for name, keys in cohort["new_family_targets"].items():
        require(set(keys) == {r["root_id"] for r in roots if name in r["family_mapping"]}, name)
    unmapped = {r["root_id"] for r in roots if not r["family_mapping"]}
    require(unmapped == set(cohort["new_without_direct_family"]), "unmapped roots")
    require(len(unmapped) == release["new_without_direct_family"] and len(cohort["new_family_targets"]) == 12,
            "family mapping totals")
    require({name: len(keys) for name, keys in cohort["new_family_targets"].items()}
            == release["new_family_memberships"], "family membership counts")
    by_source = {source: dict(Counter(r["decision"] for r in ledger if r["id"].startswith(source + "/")))
                 for source in ("c4", "dhl")}
    require(by_source == release["sources"], "decisions by source")


def verify_pilot(release):
    pilot = read(HERE / "reviews/pilot-authorization-evidence.json")
    schedule = read(HERE / "catalog/batches.json")
    expected = schedule["c4-pilot"] + schedule["dhl-pilot"]
    require(len(pilot["records"]) == len(expected) and
            {r["id"] for r in pilot["records"]} == set(expected), "calibration identities")
    for path, fingerprint in pilot["inputs"].items():
        if path == "datasets/manifest.json":
            frozen = release["registries"]["with_supplement"]
            require(frozen["version"] == pilot["registry_version"] and frozen["sha256"] == fingerprint, path)
        else:
            require(digest((ROOT / path).read_bytes()) == fingerprint, path)

    def resolve(item):
        value = read(ROOT / item["path"])
        for key in item["json_pointer"].split("/")[1:]:
            key = key.replace("~1", "/").replace("~0", "~")
            value = value[int(key) if isinstance(value, list) else key]
        return value

    for row in pilot["records"]:
        for phase in ("initial_review", "final_review"):
            item = row[phase]
            referenced = resolve(item)
            require(referenced["id"] == row["id"] and referenced["decision"] == item["decision"], row["id"])
        for evidence in row["evidence_references"]:
            resolve(evidence)
        for location in row["source_locations"] or ():
            source = (ROOT / location["path"]).read_bytes()
            require(digest(source) == location["sha256"] and
                    1 <= location["start_line"] <= location["end_line"] <= len(source.splitlines()), row["id"])


def main():
    release = read(HERE / "release.json")
    for name, fingerprint in release["artifact_sha256"].items():
        require(digest((HERE / name).read_bytes()) == fingerprint, name)
    for name, group in release["groups"].items():
        require(file_group(HERE / name) == group, name)
    roots = read(HERE / "admitted-roots.json")["entries"]
    supplement = read(HERE / "old-window-supplement.json")
    verify_cohort(release, roots, supplement)
    verify_registrations(release, roots, supplement)
    verify_pilot(release)
    for script in ("catalog_evidence.py", "review_queue.py", "dhl_bibliography.py", "dhl_history.py",
                   "progress.py", "verify_metapool.py"):
        subprocess.run([sys.executable, str(HERE / script)], check=True)
    print(f"窗内 {release['cohort_counts']['in_window']} 个根因，含新增 {len(roots)} 个。"
          f"合并清单 {release['cohort_counts']['combined']} 个，另有旧窗补录 1 个。")


if __name__ == "__main__":
    main()
