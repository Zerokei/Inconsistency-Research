"""Account for the terminal quota-limited run without inference or adjudication.

Run only with uv run. Reads frozen requests and saved results; writes new closeout
artifacts only. Missing adjudication remains unknown, including zero-findings
responses. It does not retry, replace, or reclassify any detector output.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import sys

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]
sys.path.insert(0, str(RUN / "tools"))
from detect import parse_output, schema, sha
from prepare_study_stage_v1 import validate_registry, validate_source


def load(path):
    return json.loads(path.read_text())


def save(path, value):
    with path.open("x") as handle:
        handle.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main():
    now = datetime.now(timezone.utc).isoformat()
    model_freeze = load(RUN / "protocol/final-model.freeze.v1.json")
    for path, expected in model_freeze["files"].items():
        assert sha(Path(path).read_bytes()) == expected, "Frozen final model artifact changed: " + path
    freeze = load(RUN / "protocol/val-final-v1.freeze.json")
    for path, expected in freeze["frozen_files"].items():
        assert sha((ROOT / path).read_bytes()) == expected, "Frozen validation control changed: " + path
    registry = load(ROOT / freeze["registry_path"])
    assert sha((ROOT / freeze["registry_path"]).read_bytes()) == freeze["registry_sha256"]
    validate_registry(registry, load(RUN / "protocol/family-split.v2.json"))
    seen_sources = set()
    for case in freeze["cases"]:
        for source in case["sources"].values():
            if source and source["origin_manifest"] not in seen_sources:
                validate_source(source, "v7", sha((RUN / "tools/build_input_v7.py").read_bytes()))
                seen_sources.add(source["origin_manifest"])
    spec = importlib.util.spec_from_file_location("development_schema_validator", RUN / "evaluation/audit-development-final-v1.py")
    validator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validator)
    candidates, targets, records, raw = [], [], [], {}
    schema_hash = sha(json.dumps(schema(), sort_keys=True))
    quota_failures, status_counts = [], Counter()
    by_arm = defaultdict(Counter)
    inputs_completed = defaultdict(set)
    request_keys = set()
    for q in freeze["final_requests"]:
        rid = q["request_id"]
        assert (q["input_id"], q["arm"]) not in request_keys
        request_keys.add((q["input_id"], q["arm"]))
        request_path = ROOT / q["request_path"]
        request = load(request_path)
        assert sha(request_path.read_bytes()) == q["request_sha256"]
        assert request["request_id"] == rid and request["arm"] == q["arm"]
        assert request["phase"] == "validation" and request["model"] == "gpt-6-astra"
        assert request["reasoning_effort"] == "medium" and request["tools"] is False
        assert request["schema_sha256"] == schema_hash
        for field in ["prompt", "instructions"]:
            assert sha(request[field]) == request[field + "_sha256"]
        assert request["prompt"] == (ROOT / request["input_path"]).read_text()
        expected_instructions = (RUN / "prompts/common-v1.txt").read_text()
        if q["arm"] == "obligations":
            expected_instructions += "\n\n" + (RUN / "prompts/obligations-v1.txt").read_text()
        assert request["instructions"] == expected_instructions
        folder = RUN / "results/raw" / rid
        meta = load(folder / "metadata.json")
        assert meta["request_sha256"] == q["request_sha256"]
        assert meta["request_id"] == rid and meta["arm"] == q["arm"]
        assert meta["status"] in {"ok", "failed", "insufficient_input", "refused"}
        assert meta.get("completed_at"), "Nonterminal attempt remains"
        assert meta["fresh_session"] and meta["attempt"] == 1 and meta["automatic_retries"] == 0
        assert not meta["tool_events"]
        for flag in ["--strict-config", "--ignore-user-config", "--ignore-rules", "--ephemeral"]:
            assert flag in meta["cli_arguments"]
        events = [json.loads(line) for line in (folder / "events.jsonl").read_text().splitlines() if line.strip()]
        assert not [e for e in events if e.get("item", {}).get("type") not in {None, "reasoning", "agent_message", "error"}]
        parsed_path = folder / "parsed.json"
        parsed = load(parsed_path) if parsed_path.exists() else {}
        quota = any("hit your usage limit" in str(e) for e in meta.get("errors", []))
        if meta["status"] == "ok":
            output = (folder / "output.txt").read_bytes()
            assert sha(output) == meta["output_sha256"]
            assert parse_output(output.decode()) == parsed
            validator.validate(parsed, schema())
            assert parsed["status"] == "completed" and not meta["errors"] and meta["exit_code"] == 0
            inputs_completed[q["input_id"]].add(q["arm"])
        else:
            assert quota, "Unclassified terminal failure needs explicit closeout handling"
            quota_failures.append(rid)
        raw[rid] = {"metadata": meta, "parsed": parsed}
        status_counts[meta["status"]] += 1
        by_arm[q["arm"]][meta["status"]] += 1
        records.append({"request_id": rid, "arm": q["arm"], "input_id": q["input_id"],
                        "status": meta["status"], "quota_limit_error": quota,
                        "started_at": meta["started_at"], "completed_at": meta["completed_at"],
                        "parsed_findings": len(parsed.get("findings", [])),
                        "metadata_sha256": sha((folder / "metadata.json").read_bytes()),
                        "events_sha256": sha((folder / "events.jsonl").read_bytes()),
                        "recorded_isolation_checks_passed": True})
        for finding in parsed.get("findings", []):
            candidates.append({"request_id": rid, "finding_id": finding["id"],
                               "candidate_id": "candidate-" + sha(rid + "|" + finding["id"])[:12],
                               "input_id": q["input_id"], "arm": q["arm"], "split": "validation",
                               "verdict": "unresolved", "root_cause_group": finding["id"],
                               "rationale": "No candidate source adjudication completed before quota interruption and deadline. Preserved unknown; GT absence is not falsehood. Root deduplication is also pending.",
                               "review_status": "not_adjudicated", "truth_judgment_performed": False})
        for target in q["targets"]:
            targets.append({"request_id": rid, "case_id": target["case_id"], "version": target["version"],
                            "reported": None, "supporting_finding_ids": [],
                            "rationale": "Quota-limited detector failure; target unassessed." if quota else
                            "Detector completed, but target matching/source adjudication was not completed before interruption/deadline. Zero findings does not automatically become a verified target negative.",
                            "runtime_status": meta["status"], "adjudication_status": "not_adjudicated"})
    assert len(records) == 94 and status_counts == {"ok": 10, "failed": 84}
    assert len({r["request_id"] for r in records}) == 94
    study = {"schema_version": 1, "created_at": now, "cases": freeze["cases"],
             "final_requests": freeze["final_requests"], "cohort_scope": "All validation records including secondary target; all candidate truths unassessed.",
             "status": "incomplete_quota_limited", "metrics_interpretation": "Accounting bounds only; not a measured validation comparison."}
    primary = deepcopy(study)
    primary["cases"] = [c for c in primary["cases"] if c["cohort"] == "primary"]
    primary_inputs = {s["input_id"] for c in primary["cases"] for s in c["sources"].values() if s}
    primary["final_requests"] = [q for q in primary["final_requests"] if q["input_id"] in primary_inputs]
    primary["cohort_scope"] = "Frozen primary targets and source inputs only; all failures and unknowns retained."
    for name, data in [("validation-partial.study.v1.json", study),
                       ("validation-primary.study.v1.json", primary),
                       ("validation-partial.candidate-decisions.v1.json", candidates),
                       ("validation-partial.target-decisions.v1.json", targets)]:
        save(RUN / "evaluation" / name, data)
    all_metadata = [load(p) for p in (RUN / "results/raw").glob("*/metadata.json")]
    usage = defaultdict(lambda: {"calls": 0, "statuses": Counter(), "usage": Counter(), "latency_seconds_sum": 0})
    for m in all_metadata:
        row = usage[m["phase"] + "/" + m["arm"]]
        row["calls"] += 1
        row["statuses"][m["status"]] += 1
        row["usage"].update(m.get("usage", {}))
        row["latency_seconds_sum"] += m.get("latency_seconds", 0)
    summary = {"schema_version": 1, "checked_at": now, "research_started_at": "2026-10-22T14:35:52+00:00",
               "deadline": "2026-10-22T20:35:52+00:00", "last_detector_completed_at": max(r["completed_at"] for r in records),
               "closeout_after_deadline": True, "new_inference_or_adjudication_in_closeout": False,
               "final_model_files_unchanged": True, "frozen_stage_and_registry_unchanged": True,
               "source_origin_bindings_verified": len(seen_sources), "family_and_input_split_validation_passed": True,
               "planned_calls": 94, "status_counts": dict(status_counts), "by_arm": dict(by_arm),
               "completed_call_coverage": 10 / 94, "quota_failure_ids": quota_failures,
               "unique_inputs_completed_both_arms": sum(len(a) == 2 for a in inputs_completed.values()),
               "candidate_count": len(candidates), "all_candidates_unresolved": True,
               "planned_request_target_rows": len(targets), "adjudicated_target_rows": 0,
               "main_conclusion": "No valid validation arm comparison: zero input has completed outputs from both arms, 84/94 calls failed, and all target/candidate adjudication is incomplete.",
               "records": records, "usage_all_detector_attempts": dict(usage),
               "dollar_cost": None, "dollar_cost_note": "ChatGPT subscription backend; exact dollar charges unavailable. Recorded detector usage excludes root/agent orchestration and source review usage.",
               "isolation_limit": "Audits verify saved requests, CLI controls, event logs and hashes. They do not prove unobservable backend internals.",
               "script_sha256": sha(Path(__file__).read_bytes())}
    save(RUN / "results/validation-closeout.v1.json", summary)
    print(json.dumps({k: summary[k] for k in ["status_counts", "by_arm", "candidate_count", "planned_request_target_rows", "unique_inputs_completed_both_arms", "main_conclusion"]}))


if __name__ == "__main__":
    main()
