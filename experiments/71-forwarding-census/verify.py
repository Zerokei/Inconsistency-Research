"""Verify the frozen corpus and archived results without running the census."""

import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def check_bytes(data, expected, label):
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"Digest mismatch: {label}")


def check_results():
    results = json.loads((HERE / "results.json").read_bytes())
    evaluation = json.loads((HERE / "evaluation.json").read_bytes())
    samples = json.loads((HERE / "sample-review.json").read_bytes())["rows"]
    excluded = json.loads((HERE / "fixed-selector-review.json").read_bytes())
    projects = results["projects"]
    counts = sorted(len(row["candidate_keys"]) for row in projects.values())
    all_keys = {key for row in projects.values() for key in row["candidate_keys"]}
    expected = {
        "total": sum(counts),
        "mean_including_zero": round(sum(counts) / len(counts), 3),
        "median_including_zero": median(counts),
        "p90_including_zero": counts[(9 * len(counts) + 9) // 10 - 1],
        "maximum": max(counts),
        "projects_with_candidates": sum(value > 0 for value in counts),
    }
    if any(row["candidate_count"] != len(row["candidate_keys"]) for row in projects.values()):
        raise ValueError("Project counts disagree with their candidate lists")
    if results["distribution"] != expected or len(all_keys) != sum(counts):
        raise ValueError("Candidate distribution or unique identities do not match")
    if len(projects) != results["input"]["projects"] or len(all_keys) != evaluation["staging"]["candidate_count"]:
        raise ValueError("Census and evaluation populations disagree")
    if [row["sample_id"] for row in samples] != results["sample"]["selected_ids"]:
        raise ValueError("Manual sample does not match the frozen selection")
    if {row["candidate_key"] for row in samples} != set(results["sample"]["selected_candidate_keys"]):
        raise ValueError("Sample candidate identities do not match")
    excluded_keys = {row["candidate_key"] for row in excluded}
    if len(excluded_keys) != len(excluded) or not excluded_keys <= all_keys:
        raise ValueError("Fixed-selector review contains a duplicate or unknown entry")
    for group in (evaluation["direct_gt"]["cases"], evaluation["controls"]["cases"]):
        for row in group:
            if not set(row.get("matching_candidate_keys", row.get("candidate_keys", []))) <= all_keys:
                raise ValueError(f"Unrecognized candidate in evaluation: {row['id']}")


def verify():
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    for group in ("frozen_inputs", "implementation_sha256", "result_sha256"):
        for path, expected in manifest[group].items():
            check_bytes((ROOT / path).read_bytes(), expected, path)

    registry = gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes())
    check_bytes(registry, manifest["registry_sha256"], manifest["registry_snapshot"])
    registry_sources = {
        source["path"]: source for case in json.loads(registry)["cases"]
        for source in case["source_files"]
    }
    scope = manifest["sources"]
    rows = json.loads((ROOT / scope["table"]).read_bytes())["sources"]
    units = [row for row in rows if row["runtime_active"]]
    projects = {row["project"] for row in units}
    path_count = 0
    for row in units:
        for path in row["paths"]:
            path_count += 1
            source = (ROOT / path).read_bytes()
            check_bytes(source, row["sha"], path)
            check_bytes(source, registry_sources[path]["sha256"], path)
            if row["dependency_only"]:
                lines = source.splitlines(keepends=True)
                for section in row["dependency_only"]:
                    start, end = section["start_line"], section["end_line"]
                    check_bytes(b"".join(lines[start - 1:end]), section["sha256"], f"{path}:{start}")

    actual = (len(projects), len(units), path_count)
    expected = (scope["projects"], scope["project_source_units"], scope["registered_paths"])
    if actual != expected:
        raise ValueError(f"Frozen cohort changed: {actual} vs {expected}")
    check_results()
    print(f"Verified {len(projects)} projects, {len(units)} source units and {path_count} paths.")


if __name__ == "__main__":
    verify()
