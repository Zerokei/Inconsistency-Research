"""Exercise aggregation contracts with in-memory synthetic IDs only.

No detector output is read or written. Both modules are imported without calling
their CLI main(), so neither import scans results/raw. This is implementation
verification, not a model evaluation or a scored study sample.
"""

from copy import deepcopy
from datetime import datetime, timezone
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

RUN = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ARMS = ("baseline", "obligations")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture(count=1, shared=False, splits=None, families=None):
    splits = splits or ["validation"] * count
    families = families or ["synthetic-family"] * count
    cases, requests, artifacts, seen = [], [], {}, set()
    for index in range(count):
        sources = {}
        for version in ("buggy", "fixed"):
            input_id = f"synthetic-input-{'shared' if shared else index}-{version}"
            sources[version] = {"input_id": input_id}
            for arm in ARMS:
                key = input_id, arm
                if key in seen:
                    continue
                seen.add(key)
                request_id = f"synthetic-request-{input_id}-{arm}"
                requests.append({"request_id": request_id, "input_id": input_id,
                                 "arm": arm, "split": splits[index]})
                artifacts[request_id] = {
                    "metadata": {"request_id": request_id, "status": "ok", "phase": "validation",
                                 "arm": arm, "latency_seconds": 1, "usage": {"input_tokens": 10}},
                    "parsed": {"status": "completed", "findings": []},
                }
        cases.append({"case_id": f"synthetic-case-{index}", "project": "Synthetic Project",
                      "family": families[index], "split": splits[index],
                      "eligibility": "verified_pair", "sources": sources})
    return {"study": {"cases": cases, "final_requests": requests}, "reviews": [],
            "target_decisions": [], "artifacts": artifacts}


def request_for(data, index, version, arm):
    input_id = data["study"]["cases"][index]["sources"][version]["input_id"]
    return next(r["request_id"] for r in data["study"]["final_requests"]
                if r["input_id"] == input_id and r["arm"] == arm)


def decide(data, index, version, arm, reported):
    request_id = request_for(data, index, version, arm)
    finding_id = f"synthetic-finding-{index}-{version}"
    if reported is True:
        findings = data["artifacts"][request_id]["parsed"]["findings"]
        if finding_id not in {f["id"] for f in findings}:
            findings.append({"id": finding_id})
    data["target_decisions"].append({
        "request_id": request_id, "case_id": data["study"]["cases"][index]["case_id"],
        "reported": reported, "supporting_finding_ids": [finding_id] if reported is True else [],
        "rationale": "Synthetic deterministic target decision; not an actual model judgment.",
    })


def run(module, data):
    return module.evaluate(deepcopy(data["study"]), deepcopy(data["reviews"]),
                           deepcopy(data["target_decisions"]), deepcopy(data["artifacts"]))


def summary(result, arm="baseline"):
    return next(r for r in result["summaries"] if r["split"] == "validation" and r["arm"] == arm)


def expect_value_error(module, data):
    try:
        run(module, data)
    except ValueError:
        return
    raise AssertionError("Expected ValueError for inconsistent aggregation identities or splits")


def four_combinations(module):
    data = fixture(4)
    for index, (bug, fix) in enumerate([(True, False), (True, True), (False, False), (False, True)]):
        for arm in ARMS:
            decide(data, index, "buggy", arm, bug)
            decide(data, index, "fixed", arm, fix)
    value = summary(run(module, data))
    assert value["planned_pairs"] == 4
    assert value["buggy_known_target_recall_planned"]["value"] == 0.5
    assert value["fix_target_false_alarm_rate_adjudicated"]["value"] == 0.5
    assert value["pair_success_rate_planned"]["value"] == 0.25
    assert set(value["combinations"].values()) == {1}


def missing_requests_keep_plan(module):
    data = fixture()
    data["study"]["final_requests"] = []
    data["artifacts"] = {}
    value = summary(run(module, data))
    assert value["planned_pairs"] == 1
    assert value["buggy_known_target_recall_planned"] == {"numerator": 0, "denominator": 1, "value": 0}
    assert value["pair_success_rate_planned"]["value"] == 0
    assert value["fix_target_false_alarm_rate_adjudicated"]["value"] is None
    assert value["fix_target_adjudication_coverage"]["value"] == 0


def failed_response_is_not_negative(module):
    data = fixture()
    decide(data, 0, "buggy", "baseline", True)
    decide(data, 0, "fixed", "baseline", False)
    rid = request_for(data, 0, "fixed", "baseline")
    data["artifacts"][rid]["metadata"]["status"] = "synthetic_transport_failure"
    result = run(module, data)
    row = next(r for r in result["target_rows"] if r["arm"] == "baseline")
    assert row["fixed_reported"] is None
    assert row["fixed_status"] == "synthetic_transport_failure"
    assert summary(result)["fix_target_false_alarm_rate_adjudicated"]["denominator"] == 0
    assert summary(result)["pair_success_rate_planned"]["value"] == 0


def parsed_abstention_is_preserved(module):
    data = fixture()
    decide(data, 0, "fixed", "baseline", False)
    rid = request_for(data, 0, "fixed", "baseline")
    data["artifacts"][rid]["parsed"]["status"] = "abstained"
    result = run(module, data)
    row = next(r for r in result["target_rows"] if r["arm"] == "baseline")
    assert row["fixed_reported"] is None
    assert row["fixed_status"] == "abstained", f"Observed status: {row['fixed_status']!r}"
    assert summary(result)["fix_target_false_alarm_rate_adjudicated"]["denominator"] == 0


def completed_without_target_review_is_unknown(module):
    data = fixture()
    result = run(module, data)
    row = next(r for r in result["target_rows"] if r["arm"] == "baseline")
    assert row["fixed_reported"] is None and row["fixed_status"] == "not_adjudicated"
    decide(data, 0, "fixed", "baseline", None)
    result = run(module, data)
    row = next(r for r in result["target_rows"] if r["arm"] == "baseline")
    assert row["fixed_reported"] is None and row["fixed_status"] == "unresolved"
    assert summary(result)["fix_target_false_alarm_rate_adjudicated"]["denominator"] == 0
    data["target_decisions"][0]["reported"] = False
    result = run(module, data)
    row = next(r for r in result["target_rows"] if r["arm"] == "baseline")
    assert row["fixed_reported"] is False and row["fixed_status"] == "adjudicated"
    assert summary(result)["fix_target_false_alarm_rate_adjudicated"]["denominator"] == 1


def same_input_multiple_targets_reuses_calls(module):
    data = fixture(2, shared=True)
    for index in range(2):
        for arm in ARMS:
            decide(data, index, "buggy", arm, True)
            decide(data, index, "fixed", arm, False)
            rid = request_for(data, index, "buggy", arm)
            data["reviews"].append({"request_id": rid, "finding_id": f"synthetic-finding-{index}-buggy",
                                     "verdict": "confirmed_true", "rationale": "Synthetic independent root."})
    result = run(module, data)
    value = summary(result)
    assert len(data["study"]["final_requests"]) == 4
    assert value["planned_targets"] == 2 and value["planned_pairs"] == 2
    assert value["projects"] == 1 and value["families"] == 1
    assert value["pair_success_rate_planned"]["value"] == 1
    assert sum(v["calls"] for v in result["usage_including_probe_and_development"].values()) == 4
    assert next(x for x in result["candidate_precision"] if x["arm"] == "baseline")["T"] == 2


def dedup_and_unreviewed_unknown(module):
    data = fixture()
    rid = request_for(data, 0, "buggy", "baseline")
    data["artifacts"][rid]["parsed"]["findings"] = [{"id": "synthetic-1"}, {"id": "synthetic-2"}, {"id": "synthetic-3"}]
    for fid in ("synthetic-1", "synthetic-2"):
        data["reviews"].append({"request_id": rid, "finding_id": fid, "root_cause_group": "synthetic-one-root",
                                 "verdict": "confirmed_true", "rationale": "Synthetic duplicate mapping."})
    result = run(module, data)
    value = next(x for x in result["candidate_precision"] if x["arm"] == "baseline")
    assert (value["T"], value["F"], value["U"]) == (1, 0, 1)
    assert value["precision_lower_bound"]["value"] == 0.5
    assert value["precision_upper_bound"]["value"] == 1
    assert value["adjudication_coverage"]["value"] == 0.5


def conflicting_dedup_verdicts_rejected(module):
    data = fixture()
    rid = request_for(data, 0, "buggy", "baseline")
    data["artifacts"][rid]["parsed"]["findings"] = [{"id": "synthetic-1"}, {"id": "synthetic-2"}]
    for fid, verdict in [("synthetic-1", "confirmed_true"), ("synthetic-2", "confirmed_false")]:
        data["reviews"].append({"request_id": rid, "finding_id": fid, "root_cause_group": "synthetic-one-root",
                                 "verdict": verdict, "rationale": "Synthetic inconsistent judgment."})
    expect_value_error(module, data)


def family_split_leakage_rejected(module):
    expect_value_error(module, fixture(2, splits=["development", "validation"]))


def request_case_split_mismatch_rejected(module):
    data = fixture()
    data["study"]["final_requests"][0]["split"] = "development"
    expect_value_error(module, data)


def shared_input_cross_family_split_rejected(module):
    data = fixture(2, shared=True, splits=["development", "validation"],
                   families=["synthetic-family-a", "synthetic-family-b"])
    expect_value_error(module, data)


def duplicate_request_ids_rejected(module):
    data = fixture()
    requests = data["study"]["final_requests"]
    requests[1]["request_id"] = requests[0]["request_id"]
    expect_value_error(module, data)


def null_empty_groups_are_individual_findings(module):
    for missing in (None, "", "   "):
        data = fixture()
        rid = request_for(data, 0, "buggy", "baseline")
        data["artifacts"][rid]["parsed"]["findings"] = [{"id": "synthetic-1"}, {"id": "synthetic-2"}]
        for fid in ("synthetic-1", "synthetic-2"):
            data["reviews"].append({"request_id": rid, "finding_id": fid, "root_cause_group": missing,
                                     "verdict": "confirmed_true", "rationale": "Synthetic unrelated roots."})
        result = run(module, data)
        value = next(x for x in result["candidate_precision"] if x["arm"] == "baseline")
        assert value["T"] == 2, f"Missing group {missing!r} merged {value['T']} true roots"


def illegal_group_type_rejected(module):
    data = fixture()
    rid = request_for(data, 0, "buggy", "baseline")
    data["artifacts"][rid]["parsed"]["findings"] = [{"id": "synthetic-1"}]
    data["reviews"].append({"request_id": rid, "finding_id": "synthetic-1", "root_cause_group": 17,
                             "verdict": "confirmed_true", "rationale": "Synthetic invalid group type."})
    expect_value_error(module, data)


def paired_deltas_keep_unknowns(module):
    data = fixture(2)
    for arm, buggy, fixed in [("baseline", True, False), ("obligations", False, True)]:
        decide(data, 0, "buggy", arm, buggy)
        decide(data, 0, "fixed", arm, fixed)
    decide(data, 1, "buggy", "baseline", None)
    decide(data, 1, "buggy", "obligations", True)
    result = run(module, data)
    first, second = result["paired_differences"]
    assert first["buggy_delta_when_decided"] == -1
    assert first["fix_false_alarm_delta_when_decided"] == 1
    assert second["buggy_delta_when_decided"] is None
    assert second["fix_false_alarm_delta_when_decided"] is None


def buggy_only_has_no_fix_denominator(module):
    data = fixture()
    data["study"]["cases"][0]["eligibility"] = "verified_buggy_only"
    data["study"]["cases"][0]["sources"].pop("fixed")
    decide(data, 0, "buggy", "baseline", True)
    value = summary(run(module, data))
    assert value["planned_pairs"] == 0
    assert value["buggy_known_target_recall_planned"]["value"] == 1
    assert value["fix_target_false_alarm_rate_adjudicated"]["denominator"] == 0
    assert value["pair_success_rate_planned"]["value"] is None


CHECKS = [four_combinations, missing_requests_keep_plan, failed_response_is_not_negative,
          parsed_abstention_is_preserved, completed_without_target_review_is_unknown,
          same_input_multiple_targets_reuses_calls, dedup_and_unreviewed_unknown,
          conflicting_dedup_verdicts_rejected, family_split_leakage_rejected,
          request_case_split_mismatch_rejected, shared_input_cross_family_split_rejected,
          duplicate_request_ids_rejected, null_empty_groups_are_individual_findings,
          illegal_group_type_rejected, paired_deltas_keep_unknowns, buggy_only_has_no_fix_denominator]


def check(module, function):
    try:
        function(module)
        return {"passed": True}
    except Exception as error:
        return {"passed": False, "error": type(error).__name__ + ": " + str(error)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "synthetic-check.v1.json",
                        help="New append-only result path; must not already exist")
    args = parser.parse_args()
    paths = {"v1": RUN / "tools/aggregate.py", "v2": RUN / "tools/aggregate_v2.py"}
    modules = {key: load(f"aggregate_review_{key}", path) for key, path in paths.items()}
    records = [{"check": function.__name__, **{key: check(module, function) for key, module in modules.items()}}
               for function in CHECKS]
    result = {"fixture_only": True, "actual_model_outputs_read": False,
              "raw_artifact_files_written": False, "generated_at": datetime.now(timezone.utc).isoformat(),
              "implementations": {key: {"path": str(path.relative_to(RUN)),
                                         "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                                  for key, path in paths.items()},
              "checks": records,
              "summary": {key: {"passed": sum(row[key]["passed"] for row in records), "total": len(records)}
                          for key in paths},
              "claim": "Deterministic aggregation-contract checks only; no model performance or data-adjudication validation."}
    destination = args.output.resolve()
    if not destination.is_relative_to(HERE):
        raise ValueError("Synthetic review results must remain inside aggregate-review")
    with destination.open("x") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps({"summary": result["summary"], "v2_sha256": result["implementations"]["v2"]["sha256"]}))
    if not all(row["v2"]["passed"] for row in records):
        raise SystemExit(1)
