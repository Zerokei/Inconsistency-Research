"""Aggregate explicit adjudications with request/split integrity checks (v2).

Scoring definitions are unchanged from aggregate.py. This version rejects
ambiguous final-request identities and split leakage, normalizes absent root
groups, and preserves non-completed parsed outcomes as unknown target states.
"""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

RUN = Path(__file__).resolve().parents[1]
ARMS = ("baseline", "obligations")


def ratio(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None}


def evaluate(study, reviews, target_decisions, raw):
    cases = study["cases"]
    requests = study["final_requests"]
    if len({case["case_id"] for case in cases}) != len(cases):
        raise ValueError("Duplicate case identifiers")
    family_splits = defaultdict(set)
    input_splits = defaultdict(set)
    for case in cases:
        family_splits[case["family"]].add(case["split"])
        if case["eligibility"] == "verified_pair" and not all(case.get("sources", {}).get(version) for version in ("buggy", "fixed")):
            raise ValueError("Verified pair requires both source versions")
        for source in case.get("sources", {}).values():
            if source and source.get("input_id"):
                input_splits[source["input_id"]].add(case["split"])
    if any(len(splits) > 1 for splits in family_splits.values()):
        raise ValueError("A project family crosses the development/validation boundary")
    request_index = {}
    request_ids = set()
    for request in requests:
        request_id = request["request_id"]
        if not isinstance(request_id, str) or not request_id.strip():
            raise ValueError("Final request requires a nonempty request identifier")
        if request_id in request_ids:
            raise ValueError(f"Duplicate final request identifier: {request_id}")
        request_ids.add(request_id)
        if request["arm"] not in ARMS:
            raise ValueError(f"Unknown final-request arm: {request['arm']}")
        input_splits[request["input_id"]].add(request["split"])
        key = (request["input_id"], request["arm"])
        if key in request_index:
            raise ValueError(f"Multiple final draws for input and arm: {key}")
        request_index[key] = request_id
    if any(len(splits) > 1 for splits in input_splits.values()):
        raise ValueError("A source input crosses case/request development/validation boundaries")
    verdicts = {}
    for row in reviews:
        key = (row["request_id"], row["finding_id"])
        if key in verdicts:
            raise ValueError(f"Multiple final candidate verdicts: {key}")
        if row["verdict"] not in {"confirmed_true", "confirmed_false", "unresolved"}:
            raise ValueError("Unknown candidate verdict")
        if not row.get("rationale"):
            raise ValueError("Candidate judgment requires rationale")
        actual = raw.get(row["request_id"], {}).get("parsed", {}).get("findings", [])
        if row["finding_id"] not in {finding["id"] for finding in actual}:
            raise ValueError(f"Verdict refers to missing raw candidate: {key}")
        group = row.get("root_cause_group")
        if group is not None and not isinstance(group, str):
            raise ValueError("Root-cause group must be a string or absent")
        # Null, missing and whitespace-only groups each retain the finding's
        # own identity; they must not merge unrelated findings into one group.
        group = group.strip() if isinstance(group, str) else ""
        verdicts[key] = {**row, "root_cause_group": group or row["finding_id"]}
    targets = {}
    for row in target_decisions:
        key = (row["request_id"], row["case_id"])
        if key in targets:
            raise ValueError(f"Multiple target decisions: {key}")
        if (row["reported"] is not None and not isinstance(row["reported"], bool)) or not row.get("rationale"):
            raise ValueError("Target decision must be supported true/false/unknown")
        actual_ids = {finding["id"] for finding in raw.get(row["request_id"], {}).get("parsed", {}).get("findings", [])}
        matched = set(row.get("supporting_finding_ids", []))
        if not matched.issubset(actual_ids) or (row["reported"] is True and not matched):
            raise ValueError("Positive target decision requires actual candidate evidence")
        if row["reported"] is False and matched:
            raise ValueError("Negative target decision cannot cite matching candidates")
        targets[key] = row

    def target_state(case, version, arm):
        source = case.get("sources", {}).get(version)
        if not source:
            return None, None, "source_not_available"
        request_id = request_index.get((source["input_id"], arm))
        artifact = raw.get(request_id, {})
        metadata = artifact.get("metadata", {})
        if metadata.get("status") != "ok":
            return None, request_id, metadata.get("status") or "not_run"
        parsed_status = artifact.get("parsed", {}).get("status")
        if parsed_status != "completed":
            return None, request_id, parsed_status or "parsed_status_missing"
        decision = targets.get((request_id, case["case_id"]))
        if decision is None:
            return None, request_id, "not_adjudicated"
        return decision["reported"], request_id, "adjudicated" if decision["reported"] is not None else "unresolved"

    table = []
    for case in cases:
        if case["eligibility"] not in {"verified_pair", "verified_buggy_only"}:
            continue
        for arm in ARMS:
            buggy, buggy_request, buggy_status = target_state(case, "buggy", arm)
            fixed, fixed_request, fixed_status = target_state(case, "fixed", arm)
            pair = case["eligibility"] == "verified_pair"
            if pair and buggy is not None and fixed is not None:
                combination = {(True, False): "pair_correct", (True, True): "bug_found_fix_false_alarm",
                               (False, False): "bug_missed_fix_quiet", (False, True): "both_wrong"}[(buggy, fixed)]
            else:
                combination = "pair_unknown_or_incomplete" if pair else "buggy_only"
            table.append({"case_id": case["case_id"], "project": case["project"], "family": case["family"],
                          "split": case["split"], "eligibility": case["eligibility"], "arm": arm,
                          "buggy_reported": buggy, "fixed_reported": fixed,
                          "buggy_request": buggy_request, "fixed_request": fixed_request,
                          "buggy_status": buggy_status, "fixed_status": fixed_status, "combination": combination})
    summaries = []
    for split in sorted({row["split"] for row in table}):
        for arm in ARMS:
            rows = [row for row in table if row["split"] == split and row["arm"] == arm]
            pairs = [row for row in rows if row["eligibility"] == "verified_pair"]
            fixed_decided = [row for row in pairs if row["fixed_reported"] is not None]
            pair_decided = [row for row in pairs if row["buggy_reported"] is not None and row["fixed_reported"] is not None]
            summaries.append({
                "split": split, "arm": arm, "projects": len({row["project"] for row in rows}),
                "families": len({row["family"] for row in rows}), "planned_targets": len(rows),
                "planned_pairs": len(pairs), "combinations": dict(Counter(row["combination"] for row in rows)),
                "buggy_known_target_recall_planned": ratio(sum(row["buggy_reported"] is True for row in rows), len(rows)),
                "buggy_target_adjudication_coverage": ratio(sum(row["buggy_reported"] is not None for row in rows), len(rows)),
                "fix_target_false_alarm_rate_adjudicated": ratio(sum(row["fixed_reported"] is True for row in fixed_decided), len(fixed_decided)),
                "fix_target_adjudication_coverage": ratio(len(fixed_decided), len(pairs)),
                "pair_success_rate_planned": ratio(sum(row["combination"] == "pair_correct" for row in pairs), len(pairs)),
                "pair_adjudication_coverage": ratio(len(pair_decided), len(pairs)),
            })

    candidate_rows = []
    request_definitions = {row["request_id"]: row for row in requests}
    groups = defaultdict(list)
    for request_id, request in request_definitions.items():
        for finding in raw.get(request_id, {}).get("parsed", {}).get("findings", []):
            verdict = verdicts.get((request_id, finding["id"]))
            group = verdict.get("root_cause_group", finding["id"]) if verdict else finding["id"]
            groups[(request_id, group)].append({"finding_id": finding["id"],
                                               "verdict": verdict["verdict"] if verdict else "unresolved",
                                               "review_present": verdict is not None})
    for (request_id, group), members in groups.items():
        values = {member["verdict"] for member in members}
        if len(values) > 1:
            raise ValueError(f"Conflicting verdicts inside a dedup group: {request_id}, {group}")
        request = request_definitions[request_id]
        candidate_rows.append({"request_id": request_id, "arm": request["arm"], "split": request["split"],
                               "root_cause_group": group, "verdict": next(iter(values)), "members": members})
    precision = []
    for split in sorted({request["split"] for request in requests}):
        for arm in ARMS:
            rows = [row for row in candidate_rows if row["split"] == split and row["arm"] == arm]
            counts = Counter(row["verdict"] for row in rows)
            t, f, u = (counts[key] for key in ("confirmed_true", "confirmed_false", "unresolved"))
            precision.append({"split": split, "arm": arm, "T": t, "F": f, "U": u,
                              "adjudicated_precision": ratio(t, t+f), "adjudication_coverage": ratio(t+f, t+f+u),
                              "precision_lower_bound": ratio(t, t+f+u), "precision_upper_bound": ratio(t+u, t+f+u)})
    differences = []
    by_case = defaultdict(dict)
    for row in table:
        by_case[row["case_id"]][row["arm"]] = row
    for case_id, arms in by_case.items():
        baseline, obligations = arms["baseline"], arms["obligations"]
        differences.append({"case_id": case_id, "project": baseline["project"], "family": baseline["family"],
                            "split": baseline["split"], "baseline_buggy": baseline["buggy_reported"],
                            "obligations_buggy": obligations["buggy_reported"], "baseline_fixed": baseline["fixed_reported"],
                            "obligations_fixed": obligations["fixed_reported"],
                            "buggy_delta_when_decided": int(obligations["buggy_reported"]) - int(baseline["buggy_reported"])
                            if obligations["buggy_reported"] is not None and baseline["buggy_reported"] is not None else None,
                            "fix_false_alarm_delta_when_decided": int(obligations["fixed_reported"]) - int(baseline["fixed_reported"])
                            if obligations["fixed_reported"] is not None and baseline["fixed_reported"] is not None else None})
    costs = defaultdict(lambda: {"calls": 0, "statuses": Counter(), "latency_seconds_sum": 0, "usage": Counter()})
    for request_id, artifact in raw.items():
        metadata = artifact.get("metadata", {})
        key = metadata.get("phase", "unknown") + "/" + metadata.get("arm", "unknown")
        costs[key]["calls"] += 1
        costs[key]["statuses"][metadata.get("status", "unknown")] += 1
        costs[key]["latency_seconds_sum"] += metadata.get("latency_seconds", 0)
        costs[key]["usage"].update({key: value for key, value in metadata.get("usage", {}).items() if isinstance(value, (int, float))})
    return {"summaries": summaries, "target_rows": table, "candidate_precision": precision,
            "deduplicated_candidates": candidate_rows, "paired_differences": differences,
            "usage_including_probe_and_development": dict(costs),
            "limitations": ["Retrospective project-family split; not an unseen benchmark.",
                            "Fix false-alarm rates concern verified repaired target claims, not global project safety.",
                            "Unknowns are retained and coverage reported; no FP is inferred merely from absent GT.",
                            "Latency sum is aggregate call time, not wall-clock elapsed time; subscription dollar cost is unknown."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("reviews", type=Path)
    parser.add_argument("target_decisions", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    raw = {}
    for metadata_path in sorted((RUN / "results/raw").glob("*/metadata.json")):
        metadata = json.loads(metadata_path.read_text())
        parsed_path = metadata_path.parent / "parsed.json"
        raw[metadata["request_id"]] = {"metadata": metadata, "parsed": json.loads(parsed_path.read_text()) if parsed_path.exists() else {}}
    result = evaluate(json.loads(args.study.read_text()), json.loads(args.reviews.read_text()),
                      json.loads(args.target_decisions.read_text()), raw)
    result["source_hashes"] = {str(path.relative_to(RUN)): hashlib.sha256(path.read_bytes()).hexdigest()
                               for path in (args.study.resolve(), args.reviews.resolve(), args.target_decisions.resolve())}
    result["generated_at"] = datetime.now(timezone.utc).isoformat()
    with args.output.open("x") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps({"output": str(args.output), "targets": len(result["target_rows"]), "candidate_groups": len(result["deduplicated_candidates"])}))


if __name__ == "__main__":
    main()
