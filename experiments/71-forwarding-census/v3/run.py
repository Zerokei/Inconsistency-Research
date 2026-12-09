"""Replay the frozen corpus with two evidence policies and compare against experiment 71 v2."""

import argparse
from collections import Counter
from functools import partial
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
ROOT = BASE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT)]
census = import_module("experiments.71-forwarding-census.census")
evaluator = import_module("experiments.71-forwarding-census.evaluate")


def read(path: Path):
    return json.loads(path.read_bytes())


def evidence_counts(staging):
    """Project new frames to the v2 fields so a coordinate alone cannot count as a new witness."""
    records = {}
    for entry in staging["all_candidates"]:
        counts = Counter()
        for variant in entry["variants"]:
            identity = (variant["source_sha256"], variant["declaration"], variant["signature"],
                        variant["entry"]["start_offset"])
            for witness in variant["forwarding_paths"]:
                frames = [{k: v for k, v in frame.items() if k != "start_offset"} for frame in witness["call_path"]]
                evidence = {**witness, "call_path": frames}
                counts[identity, json.dumps(evidence, sort_keys=True)] += 1
        records[entry["candidate_key"]] = counts
    return records


def compare(old_results, results, old_records, new_records):
    if results["input"] != old_results["input"] or results["syntax_scope"] != old_results["syntax_scope"]:
        raise ValueError("input or candidate scope differs from v2")
    if results["projects"] != old_results["projects"]:
        raise ValueError("candidate keys differ from v2 in an evidence-only revision")
    changed = {}
    lost = 0
    for project, row in results["projects"].items():
        for key in row["candidate_keys"]:
            before, after = old_records[key], new_records[key]
            lost += (before - after).total()
            if before != after:
                changed.setdefault(project, []).append({
                    "candidate_key": key, "v2": before.total(), "this_run": after.total(),
                })
    totals = [rows.total() for rows in new_records.values()]
    return {
        "projects": len(results["projects"]), "candidates": results["candidate_count"],
        "same_candidate_keys_in_every_project": True, "lost_v2_evidence": lost,
        "evidence_records": sum(totals), "max_records_per_candidate": max(totals, default=0),
        "changed_candidates": sum(map(len, changed.values())), "changes_by_project": changed,
    }


def verify_frames(staging):
    """Independently check recorded coordinates and adjacency against the registered source text."""
    sources = {}
    checked = set()
    frames = 0
    for entry in staging["all_candidates"]:
        for variant in entry["variants"]:
            digest = variant["source_sha256"]
            if digest not in sources:
                raw = (ROOT / variant["paths"][0]).read_bytes()
                if sha256(raw).hexdigest() != digest:
                    raise ValueError("evidence source hash mismatch")
                sources[digest] = raw.decode("utf-8")
            source = sources[digest]
            for witness in variant["forwarding_paths"]:
                path = witness["call_path"]
                if (path[0]["declaration"], path[0]["function"]) != (variant["declaration"], variant["signature"]):
                    raise ValueError("evidence starts at a different entry")
                if any(value != witness["call"][field] for field, value in path[-1].items()):
                    raise ValueError("last frame does not match its call site")
                for i, frame in enumerate(path):
                    frames += 1
                    target = path[i + 1]["function"].split("(", 1)[0] if i + 1 < len(path) else "call"
                    offset = frame["start_offset"]
                    location = (digest, offset, frame["line"], target)
                    if location not in checked:
                        match = re.match(r"[A-Za-z_$][\w$]*", source[offset:offset + len(target) + 1])
                        if (not match or match.group() != target
                                or source.count("\n", 0, offset) + 1 != frame["line"]):
                            raise ValueError(f"invalid frame at {variant['paths'][0]}:{frame['line']}")
                        checked.add(location)
    return {"frames_checked": frames, "distinct_source_locations": len(checked)}


def score(staging):
    result = evaluator.evaluate(staging, read(BASE / "oracle.json"))
    del result["manual_source_crosscheck"]  # Frozen handwritten notes apply only to v1.
    result["schema_version"] = "forwarding-census-evaluation-branch-evidence-v3"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output-dir", type=Path)
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--v2-staging", required=True, type=Path, help="complete frozen v2 paths")
    parser.add_argument("--staging-dir", type=Path, help="optional destination for both complete paths files")
    args = parser.parse_args()
    if args.output_dir and args.output_dir.resolve() in {BASE, BASE / "v2"}:
        parser.error("choose a destination outside the historical output directories")
    reader = census.analyze_source
    if Path(reader.__code__.co_filename).resolve() != HERE / "flows.py":
        raise RuntimeError("expected the v3 reader")
    results, primary = census.collect()
    # Both calls run the real static reader. The frozen driver takes that callable from module scope.
    census.analyze_source = partial(reader, all_incoming=True)
    try:
        expanded_results, expanded = census.collect()
    finally:
        census.analyze_source = reader

    # Baseline evidence and GT are first accessed after both enumerations have completed.
    old_bytes = args.v2_staging.read_bytes()
    if sha256(old_bytes).hexdigest() != read(BASE / "v2/manifest.json")["staging_sha256"]:
        raise ValueError("v2 evidence hash mismatch")
    old_results = read(BASE / "v2/results.json")
    old_records = evidence_counts(json.loads(old_bytes))
    report = {"registry_version": results["input"]["registry_version"],
              "v2_evidence_records": sum(r.total() for r in old_records.values())}
    stage_hashes = {}
    if args.staging_dir:
        args.staging_dir.mkdir(parents=True, exist_ok=True)
    for name, stats, stage in (("primary", results, primary), ("all_predecessors", expanded_results, expanded)):
        comparison = compare(old_results, stats, old_records, evidence_counts(stage))
        if comparison["lost_v2_evidence"]:
            raise ValueError("a previously staged witness was lost")
        evaluation = score(stage)
        report[name] = {**comparison, **verify_frames(stage), "direct_gt": evaluation["direct_gt"]["matched"],
                        "registered_branches": evaluation["direct_gt"]["registered_business_branch_matched"]}
        if name == "primary":
            primary_evaluation = evaluation
        stage_bytes = census.encode(stage).encode()
        stage_hashes[name] = sha256(stage_bytes).hexdigest()
        if args.staging_dir:
            (args.staging_dir / f"{name}-paths.json").write_bytes(stage_bytes)
    files = {"results.json": results, "evaluation.json": primary_evaluation, "comparison.json": report}
    if args.check:
        manifest = read(HERE / "manifest.json")
        if stage_hashes != manifest["staging_sha256"]:
            raise ValueError("complete evidence differs from the frozen run")
        for path, digest in manifest["file_sha256"].items():
            if sha256((ROOT / path).read_bytes()).hexdigest() != digest:
                raise ValueError(f"frozen file changed: {path}")
    else:
        args.output_dir.mkdir(parents=True, exist_ok=True)
    for filename, value in files.items():
        raw = census.encode(value).encode()
        if args.check:
            if raw != (HERE / filename).read_bytes():
                raise ValueError(f"rebuilt output differs from {filename}")
        else:
            (args.output_dir / filename).write_bytes(raw)
    for name, digest in stage_hashes.items():
        print(f'{name}: {report[name]["candidates"]} candidates, {report[name]["evidence_records"]} evidence records, {digest}')


if __name__ == "__main__":
    main()
