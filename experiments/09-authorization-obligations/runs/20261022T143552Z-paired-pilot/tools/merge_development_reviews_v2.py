"""Assemble append-only development adjudications; never call a detector."""
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]


def read(path):
    return json.loads(path.read_text())


def ref(path):
    return {"path": str(path.relative_to(ROOT)),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def save(path, value):
    with path.open("x") as handle:
        handle.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def second_rows(document):
    for key in ("reviews", "candidates", "candidate_reviews"):
        for row in document.get(key, []):
            if "candidate_id" in row and "verdict" in row:
                yield row
    for group in document.get("groups", []):
        for candidate in group.get("candidates", []):
            yield {**group, **candidate}


def main():
    freeze_path = RUN / "protocol/dev-final-v1.freeze.json"
    freeze = read(freeze_path)
    review_dir = RUN / "evaluation/reviews"
    prefixes = ["development-dc", "dev-final-root", "dev-final-a", "dev-final-b", "dev-final-c"]
    candidate_paths = [review_dir / (p + ".candidate-decisions." +
                       ("draft.v1.json" if p == "development-dc" else "v1.json")) for p in prefixes]
    target_paths = [review_dir / (p + ".target-decisions." +
                    ("draft.v1.json" if p == "development-dc" else "v1.json")) for p in prefixes]
    second_paths = [review_dir / name for name in [
        "dev-final-a.jpeg-second-review.v1.json",
        "dev-final-a.superposition-second-review.v1.json",
        "dev-final-b.second-review.taxonomy.v1.json",
        "dev-final-c.maple-nftx-second-review.v1.json",
        "dev-final-c.second-review.taxonomy.v1.json",
        "dev-final.root-scope-second-review.v1.json",
    ]]
    # A missing second review is a visible blocker to assembly, not permission
    # to accept an unreviewed novel finding as true.
    for path in candidate_paths + target_paths + second_paths:
        if not path.exists():
            raise FileNotFoundError(path)
    seconds = {}
    for path in second_paths:
        for row in second_rows(read(path)):
            seconds.setdefault(row["candidate_id"], []).append((row, ref(path)))
    candidates = []
    for path in candidate_paths:
        for original in read(path):
            row = deepcopy(original)
            row["first_review_verdict"] = row["verdict"]
            row["first_review_reference"] = ref(path)
            row["second_reviews"] = []
            for second, reference in seconds.get(row["candidate_id"], []):
                row["second_reviews"].append({"reference": reference, "verdict": second["verdict"],
                                               "rationale": second["rationale"],
                                               "reviewer": second.get("reviewer", "assistant/root")})
            verdicts = {row["verdict"]} | {x["verdict"] for x in row["second_reviews"]}
            if len(verdicts) != 1:
                row["verdict"] = "unresolved"
                row["rationale"] += "\nIndependent review disagreement is unresolved; all original opinions retained."
            matched = row.get("matched_target_case_ids", row.get("matching_frozen_case_ids", []))
            row["matched_target_case_ids"] = matched
            if row["verdict"] == "confirmed_true" and not matched and not row["second_reviews"]:
                row["verdict"] = "unresolved"
                row["rationale"] += "\nNovel candidate has no completed independent second review; retained unresolved."
            row["adjudication_status"] = "final_development_review_with_explicit_unknowns"
            row["draft_for_root_merge"] = False
            candidates.append(row)
    targets = [deepcopy(row) for path in target_paths for row in read(path)]
    for row in targets:
        row["draft_for_root_merge"] = False
    # Exact coverage is checked against saved detector output, not expected
    # counts or the number of first-review annotations.
    expected_candidates = set()
    for request in freeze["final_requests"]:
        parsed = read(RUN / "results/raw" / request["request_id"] / "parsed.json")
        expected_candidates.update((request["request_id"], f["id"]) for f in parsed["findings"])
    actual_candidates = [(r["request_id"], r["finding_id"]) for r in candidates]
    expected_targets = {(q["request_id"], t["case_id"]) for q in freeze["final_requests"] for t in q["targets"]}
    actual_targets = [(r["request_id"], r["case_id"]) for r in targets]
    assert len(actual_candidates) == len(set(actual_candidates))
    assert set(actual_candidates) == expected_candidates
    assert len(actual_targets) == len(set(actual_targets))
    assert set(actual_targets) == expected_targets
    study = {"schema_version": 1, "split": "development", "created_at": datetime.now(timezone.utc).isoformat(),
             "freeze": ref(freeze_path), "cases": freeze["cases"], "final_requests": freeze["final_requests"],
             "cohort_scope": "All development requests; secondary candidates included. Use development-primary for main metrics.",
             "validation_outputs_accessed": False}
    primary = deepcopy(study)
    primary["cases"] = [c for c in primary["cases"] if c["cohort"] == "primary"]
    input_ids = {s["input_id"] for c in primary["cases"] for s in c["sources"].values() if s}
    primary["final_requests"] = [q for q in primary["final_requests"] if q["input_id"] in input_ids]
    primary["cohort_scope"] = "Primary cases and their inputs only; unchanged frozen eligibility, failures and unknowns retained."
    evidence = {"created_at": study["created_at"], "inputs": [ref(p) for p in candidate_paths + target_paths + second_paths],
                "candidate_verdicts": dict(Counter(r["verdict"] for r in candidates)),
                "candidate_rows": len(candidates), "target_rows": len(targets),
                "primary_request_count": len(primary["final_requests"]),
                "unreviewed_novel_true_candidates": [r["candidate_id"] for r in candidates
                    if r["verdict"] == "confirmed_true" and not r["matched_target_case_ids"] and not r["second_reviews"]],
                "review_method": "Assistant static source reviews, some unblinded and historically informed; no human adjudication or EVM replay.",
                "script": ref(Path(__file__))}
    assert not evidence["unreviewed_novel_true_candidates"]
    for name, data in [("development-final.study.v2.json", study),
                       ("development-primary.study.v2.json", primary),
                       ("development-final.candidate-decisions.v2.json", candidates),
                       ("development-final.target-decisions.v2.json", targets),
                       ("development-final.review-assembly.v2.json", evidence)]:
        save(RUN / "evaluation" / name, data)
    print(json.dumps({k: evidence[k] for k in ["candidate_verdicts", "candidate_rows", "target_rows", "primary_request_count"]}))


if __name__ == "__main__":
    main()
