"""Replay experiment 71 with the v2 local type reader, then score the frozen cases."""

import argparse
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
ROOT = BASE.parents[1]
# The original census imports its reader as `flows`. Select this version
# before importing that driver, leaving its corpus, filters and keys intact.
sys.path[:0] = [str(HERE), str(ROOT)]
census = import_module("experiments.71-forwarding-census.census")
evaluate = import_module("experiments.71-forwarding-census.evaluate")


def read(path: Path):
    return json.loads(path.read_bytes())


def compare(before, after, old_staging, staging):
    if before["input"] != after["input"] or before["syntax_scope"] != after["syntax_scope"]:
        raise ValueError("source scope or candidate rule changed")
    if before["projects"].keys() != after["projects"].keys():
        raise ValueError("different project denominator")
    old_entries = {row["candidate_key"]: row for row in old_staging["all_candidates"]}
    entries = {row["candidate_key"]: row for row in staging["all_candidates"]}
    changes = {}
    retained = added = removed = 0
    for project, old_row in before["projects"].items():
        old = set(old_row["candidate_keys"])
        new = set(after["projects"][project]["candidate_keys"])
        retained += len(old & new)
        added += len(new - old)
        removed += len(old - new)
        if old != new:
            changes[project] = {
                "before": len(old), "after": len(new),
                "removed_keys": sorted(old - new),
                "added_entries": {
                    key: sorted({f'{v["declaration"]}.{v["signature"]}' for v in entries[key]["variants"]})
                    for key in sorted(new - old)
                },
            }
    return {
        "projects": len(before["projects"]), "changed_projects": changes,
        "unchanged_projects": len(before["projects"]) - len(changes),
        "retained": retained, "added": added, "removed": removed,
        "retained_keys_with_changed_evidence": sorted(
            key for key in old_entries.keys() & entries.keys() if old_entries[key] != entries[key]),
        "same_sample_ids": old_staging["sample_ids"] == staging["sample_ids"],
        "v1_distribution": before["distribution"], "v2_distribution": after["distribution"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output-dir", type=Path, help="directory for rebuilt statistics and evaluation")
    mode.add_argument("--check", action="store_true", help="replay and compare all frozen v2 outputs")
    parser.add_argument("--baseline-staging", required=True, type=Path,
                        help="complete paths from the frozen v1 census, used for comparison after enumeration")
    parser.add_argument("--staging", type=Path, help="optional output for the full intermediate paths")
    args = parser.parse_args()
    if args.output_dir and args.output_dir.resolve() == BASE:
        parser.error("choose a destination outside the frozen v1 outputs")
    if Path(census.analyze_source.__code__.co_filename).resolve() != HERE / "flows.py":
        raise RuntimeError("the census did not import the v2 reader")

    results, staging = census.collect()
    # Read labels and baseline keys only after the complete candidate set exists.
    old_bytes = args.baseline_staging.read_bytes()
    if sha256(old_bytes).hexdigest() != read(BASE / "manifest.json")["replay"]["staging_sha256"]:
        raise ValueError("v1 staging does not match the frozen evidence hash")
    assessment = evaluate.evaluate(staging, read(BASE / "oracle.json"))
    del assessment["manual_source_crosscheck"]  # These handwritten notes describe the v1 run.
    assessment["schema_version"] = "forwarding-census-evaluation-local-types-v2"
    delta = compare(read(BASE / "results.json"), results, json.loads(old_bytes), staging)
    outputs = {"results.json": results, "evaluation.json": assessment, "comparison.json": delta}
    stage_bytes = census.encode(staging).encode()
    if args.check:
        manifest = read(HERE / "manifest.json")
        for relative, expected in manifest["file_sha256"].items():
            if sha256((ROOT / relative).read_bytes()).hexdigest() != expected:
                raise ValueError(f"frozen file changed: {relative}")
        if sha256(stage_bytes).hexdigest() != manifest["staging_sha256"]:
            raise ValueError("complete evidence paths differ from the frozen run")
    else:
        args.output_dir.mkdir(parents=True, exist_ok=True)
    for filename, data in outputs.items():
        raw = census.encode(data).encode()
        if args.check:
            if raw != (HERE / filename).read_bytes():
                raise ValueError(f"replay differs from {filename}")
        else:
            (args.output_dir / filename).write_bytes(raw)
    if args.staging:
        args.staging.parent.mkdir(parents=True, exist_ok=True)
        args.staging.write_bytes(stage_bytes)
    print(f'{delta["projects"]} projects, {delta["retained"]} retained, '
          f'{delta["added"]} added, {delta["removed"]} removed')
    print(f'staging sha256: {sha256(stage_bytes).hexdigest()}')


if __name__ == "__main__":
    main()
