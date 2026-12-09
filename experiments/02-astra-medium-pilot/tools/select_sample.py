#!/usr/bin/env python3
"""Freeze a reproducible, outcome-balanced 12-audit pilot; no model calls."""

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path
import random
import sys


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from src.detection.input_builder import build_project_input


SEED = 20261004
MAX_BUNDLE_CHARS = 700_000
DATASETS = ("Code4rena", "DeFiHackLabsCVEs")
MODELS = ("claude-opus-4.7", "gpt-codex-5.3", "glm-5.1")
RUBRICS = ("lenient", "strict")
CATEGORIES = ("all_three_full_recall", "mixed", "common_fn")
BASELINE = ROOT / "experiments/01-baseline/results"
OUTPUT = ROOT / "experiments/02-astra-medium-pilot/sample.json"


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def main() -> None:
    rng = random.Random(SEED)
    evaluations = {}
    provenance = {}
    for model, rubric in product(MODELS, RUBRICS):
        path = BASELINE / "eval" / f"{model}_{rubric}.json"
        data = json.loads(path.read_text())
        entries = data["entries"]
        evaluations[model, rubric] = {entry["audit_id"]: entry for entry in entries}
        assert len(entries) == len(evaluations[model, rubric]) == 130
        provenance[path.relative_to(ROOT).as_posix()] = digest(path.read_bytes())
    cohort = set(evaluations[MODELS[0], RUBRICS[0]])
    assert all(set(entries) == cohort for entries in evaluations.values())

    records = []
    excluded = []
    for audit_id in sorted(cohort):
        audit_dir = ROOT / "datasets" / audit_id
        source_dir = audit_dir / "source_code"
        source_files = []
        source_chars = 0
        nonempty_source = False
        for path in sorted(source_dir.rglob("*.sol")):
            if not path.is_file():
                continue
            data = path.read_bytes()
            content = data.decode("utf-8", errors="replace")
            source_chars += len(content)
            nonempty_source |= bool(content.strip())
            source_files.append({"path": path.relative_to(source_dir).as_posix(),
                                 "bytes": len(data), "sha256": digest(data)})
        bundle = build_project_input(audit_dir)
        entries = [evaluations[model, "lenient"][audit_id] for model in MODELS]
        common_fn = sorted(set.intersection(*[
            {finding["vuln_id"] for finding in entry["fn"]} for entry in entries
        ]))
        gt_counts = {evaluations[model, rubric][audit_id]["recall_total"]
                     for model, rubric in product(MODELS, RUBRICS)}
        assert len(gt_counts) == 1
        category = ("all_three_full_recall"
                    if all(e["recall_score"] == e["recall_total"] for e in entries)
                    else "common_fn" if common_fn else "mixed")
        record = {
            "audit_id": audit_id,
            "dataset": audit_id.split("/", 1)[0],
            "source_dir": source_dir.relative_to(ROOT).as_posix(),
            "source_chars": source_chars,
            "source_bundle_chars": len(bundle),
            "source_bundle_sha256": digest(bundle.encode("utf-8")),
            "source_files": source_files,
            "gt_count": next(iter(gt_counts)),
            "baseline_outcome_group": category,
            "baseline_lenient_common_fn_ids": common_fn,
            "baseline_metrics": {},
        }
        for model in MODELS:
            meta_path = BASELINE / "raw" / audit_id / f"{model}.meta.json"
            meta = json.loads(meta_path.read_text())
            scores = {"detection_completed": bool(meta.get("output_chars"))}
            for rubric in RUBRICS:
                entry = evaluations[model, rubric][audit_id]
                scores[rubric] = {key: entry[key] for key in (
                    "recall_score", "recall_total", "recall_pct",
                    "precision_matched", "precision_total", "precision_pct")}
                scores[rubric]["fn_vuln_ids"] = sorted(f["vuln_id"] for f in entry["fn"])
            record["baseline_metrics"][model] = scores
        reasons = []
        if not nonempty_source:
            reasons.append("no_nonempty_solidity_source")
        if len(bundle) > MAX_BUNDLE_CHARS:
            reasons.append("source_bundle_exceeds_700000_char_pilot_cap")
        if reasons:
            excluded.append({key: record[key] for key in (
                "audit_id", "source_chars", "source_bundle_chars",
                "source_bundle_sha256", "gt_count", "baseline_outcome_group")}
                            | {"reasons": reasons})
        else:
            records.append(record)

    selected = []
    strata_summary = []
    for dataset in DATASETS:
        eligible = sorted((r for r in records if r["dataset"] == dataset),
                          key=lambda r: (r["source_bundle_chars"], r["audit_id"]))
        n = len(eligible)
        pair_options = []
        for index, stratum in enumerate(("small", "medium", "large")):
            members = eligible[index * n // 3:(index + 1) * n // 3]
            for rank, record in enumerate(members, start=1):
                record["length_stratum"] = stratum
                record["stratum_rank"] = rank
                record["stratum_population"] = len(members)
            larger_half = {r["audit_id"] for r in members[len(members) // 2:]}
            options = defaultdict(list)
            for pair in combinations(members, 2):
                if stratum == "large" and not any(r["audit_id"] in larger_half for r in pair):
                    continue
                counts = Counter(r["baseline_outcome_group"] for r in pair)
                profile = tuple(counts[c] for c in CATEGORIES)
                options[profile].append(pair)
            pair_options.append(options)
            strata_summary.append({
                "dataset": dataset, "length_stratum": stratum,
                "population": len(members),
                "source_bundle_chars_min": members[0]["source_bundle_chars"],
                "source_bundle_chars_max": members[-1]["source_bundle_chars"],
                "outcome_group_population": dict(sorted(Counter(
                    r["baseline_outcome_group"] for r in members).items())),
                "upper_half_min_chars": members[len(members) // 2]["source_bundle_chars"],
            })
        allocations = list(product(*(sorted(options) for options in pair_options)))

        def allocation_score(profiles):
            totals = [sum(profile[i] for profile in profiles) for i in range(3)]
            return (sum(abs(count - 2) for count in totals),
                    sum(max(profile) == 2 for profile in profiles))

        best = min(map(allocation_score, allocations))
        allocation = rng.choice([p for p in allocations if allocation_score(p) == best])
        for options, profile in zip(pair_options, allocation):
            selected.extend(rng.choice(options[profile]))

    assert len(selected) == len({r["audit_id"] for r in selected}) == 12
    assert all(sum(r["dataset"] == ds and r["length_stratum"] == s for r in selected) == 2
               for ds, s in product(DATASETS, ("small", "medium", "large")))
    document = {
        "schema_version": 1,
        "experiment_id": "02-astra-medium-pilot",
        "seed": SEED,
        "selection_rule": {
            "sampling_frame": "130 audit IDs shared by all six baseline evaluation files",
            "exclusions": "No nonempty Solidity source, or source bundle >700000 characters",
            "size_measure": "len(build_project_input(audit_dir)); includes identical baseline file markers/header",
            "stratification": "For each dataset sort eligible audits by (source_bundle_chars, audit_id); split at floor(n/3) and floor(2n/3); select two from each bin",
            "outcome_groups": {
                "all_three_full_recall": "All three baseline models detect all GT vulnerabilities under lenient scoring",
                "common_fn": "At least one same GT vulnerability missed by all three under lenient scoring",
                "mixed": "Remaining audits: incomplete individual recalls but no shared three-model FN",
            },
            "balancing": "Within each dataset choose group-count allocations minimizing absolute deviation from two per outcome group, then minimizing same-group pairs within size bins; seeded uniform choice among tied allocations and then among eligible pairs for each chosen allocation",
            "large_input_coverage": "Each dataset's large-bin pair includes at least one audit from the upper half of that bin",
            "randomness": "Python random.Random(20261004), datasets Code4rena then DeFiHackLabsCVEs, sorted IDs and profiles",
            "source_hash": "source_bundle_sha256 hashes UTF-8 bytes of exact build_project_input output; per-file SHA256 hashes original bytes",
            "model_input_restriction": "Selection metadata, GT counts, baseline scores and outcome groups are for analysis only and must not be included in detector prompts",
        },
        "baseline_eval_sha256": provenance,
        "population": {"baseline_audits": 130, "eligible_audits": len(records),
                       "excluded_audits": len(excluded), "selected_audits": len(selected),
                       "selected_gt_vulns": sum(r["gt_count"] for r in selected)},
        "strata": strata_summary,
        "excluded": excluded,
        "biases": [
            "Exploratory pilot, not a random estimate of the full benchmark: equal dataset weights, equal size bins and deliberate balancing on historical lenient outcomes",
            "Outcome balancing oversamples rare difficult DeFi audits; baseline metadata is never supplied to the detector",
            "Excludes three very large Code4rena audits and one empty-source DeFi audit; no conclusion about those cases or full-cohort completion rate",
            "Large-bin upper-half coverage deliberately increases input-size stress relative to unrestricted random pairs",
            "Historical scores include GLM completion failures as FN; outcome labels do not distinguish failure to run from failure to reason",
            "Single run per audit cannot estimate stochastic variance; the small cohort supports feasibility and paired exploratory comparisons only",
        ],
        "audits": selected,
    }
    OUTPUT.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}: {len(selected)} audits, {document['population']['selected_gt_vulns']} GT vulnerabilities")
    for record in selected:
        print(record["dataset"], record["length_stratum"], record["source_bundle_chars"],
              record["baseline_outcome_group"], record["audit_id"])


if __name__ == "__main__":
    main()
