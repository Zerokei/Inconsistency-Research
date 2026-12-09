"""Audit paired runtime artifacts and report actual usage without model calls."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import statistics
import sys

EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP.parents[1]))
from src.artifacts import read_json
PARENT = EXP.parent / "02-astra-medium-pilot"


def read(path):
    return read_json(path, EXP.parents[1])


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def aggregate(metas):
    complete = [m for m in metas if m.get("completed_at")]
    counters = Counter()
    for m in metas:
        counters.update(m.get("usage", {}))
    return {
        "attempts": len(metas), "status_counts": dict(Counter(m["status"] for m in metas)),
        "usage_reporting_attempts": sum(bool(m.get("usage")) for m in metas),
        "usage_as_reported": dict(counters),
        "latency_sum_seconds": round(sum(m.get("latency_seconds", 0) for m in metas), 2),
        "latency_median_seconds": statistics.median([m["latency_seconds"] for m in complete]) if complete else None,
        "first_started_at": min((m["started_at"] for m in metas), default=None),
        "last_completed_at": max((m["completed_at"] for m in complete), default=None),
        "tool_activity_events": sum(len(m.get("tool_events", [])) for m in metas),
    }


def normalized_args(meta):
    return [v.replace('model_reasoning_effort="high"', 'model_reasoning_effort="medium"')
            for v in meta["cli_arguments"]]


def main():
    sample = read(EXP / "sample.json")
    expected = {a["audit_id"] for a in sample["audits"]}
    scores = read(EXP / "results/eval/pilot_summary.json")
    if not scores["complete"] or {a["audit_id"] for a in scores["response_sources"]} != expected:
        raise SystemExit("Runtime summary requires a complete validated evaluation of the frozen cohort")
    medium, high, checks = [], [], []
    for audit in sample["audits"]:
        aid = audit["audit_id"]
        mp = PARENT / "results/raw" / aid / "gpt-6-astra-medium.txt"
        hp = EXP / "results/raw" / aid / "gpt-6-astra-high.txt"
        mm = read(mp.with_suffix(".meta.json"))
        hm = read(hp.with_suffix(".meta.json"))
        if hm["status"] not in {"ok", "failed"} or not hm.get("completed_at"):
            raise SystemExit(f"Detector still incomplete: {aid}")
        medium.append(mm)
        high.append(hm)
        valid = {
            "same_prompt": mm["prompt_sha256"] == hm["prompt_sha256"] == audit["source_bundle_sha256"],
            "same_instructions": mm["instructions_sha256"] == hm["instructions_sha256"],
            "same_model": mm["model_id"] == hm["model_id"] == "gpt-6-astra",
            "expected_effort": mm["reasoning_effort"] == "medium" and hm["reasoning_effort"] == "high",
            "same_cli_version": mm["cli_version"] == hm["cli_version"],
            "same_arguments_except_effort": normalized_args(mm) == normalized_args(hm),
            "no_tools": not mm.get("tool_events") and not hm.get("tool_events"),
            "medium_output_hash": mm["output_sha256"] == digest(mp.read_text()),
            "high_output_hash": hm["status"] != "ok" or hm["output_sha256"] == digest(hp.read_text()),
        }
        checks.append({"audit_id": aid, "checks": valid, "passed": all(valid.values())})
    judges = []
    for p in sorted((EXP / "responses/eval").glob("*.meta.json")):
        meta = read(p)
        assert meta["reasoning_effort"] == "medium" and meta["model_id"] == "gpt-6-astra"
        out = p.with_name(p.name.removesuffix(".meta.json") + ".json")
        if meta["status"] == "ok":
            assert digest(out.read_text()) == meta["output_sha256"] and not meta["tool_events"]
        judges.append(meta)
    if (len(judges) != len(expected) or {m["audit_id"] for m in judges} != expected
            or any(m["status"] != "ok" or not m.get("completed_at") for m in judges)):
        raise SystemExit("Runtime summary requires all cohort judge calls to finish successfully")
    m, h, j = map(aggregate, (medium, high, judges))
    ratios = {}
    for key in ("input_tokens", "output_tokens", "reasoning_output_tokens"):
        den = m["usage_as_reported"].get(key, 0)
        ratios[key] = round(h["usage_as_reported"].get(key, 0) / den, 4) if den else None
    ratios["latency_sum"] = round(h["latency_sum_seconds"] / m["latency_sum_seconds"], 4)
    after_path = EXP / "results/usage-after.json"
    before = read(EXP / "results/usage-before.json")
    quota = {"reset_used": False, "note": "Shared account use includes this chat and other activity; not an isolated experiment bill."}
    if after_path.exists():
        after = read(after_path)
        bw = before["rateLimitsByLimitId"]["codex"]["primary"]
        aw = after["rateLimitsByLimitId"]["codex"]["primary"]
        quota.update(before_used_percent=bw["usedPercent"], after_used_percent=aw["usedPercent"],
                     same_reset_window=bw["resetsAt"] == aw["resetsAt"],
                     change_percentage_points=aw["usedPercent"] - bw["usedPercent"])
    start = min(x["first_started_at"] for x in (h, j) if x["first_started_at"])
    end = max(x["last_completed_at"] for x in (h, j) if x["last_completed_at"])
    summary = {"medium_detection_same_11": m, "high_detection": h, "evaluation": j,
               "high_over_medium_detector_ratio": ratios, "artifact_checks": checks,
               "all_checks_passed": all(x["passed"] for x in checks), "quota": quota,
               "elapsed_wall_seconds": round((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds(), 2),
               "caveats": ["Single run per effort; time differences include service and cache variability.",
                           "Cache tokens are included in input; reasoning tokens are included in output. Do not double count.",
                           "CLI arguments attest requested settings, not independent server model identity."]}
    repo = EXP.parents[1]
    paths = [EXP / "sample.json", *sorted((EXP / "tools").glob("*.py")),
             PARENT / "tools/evaluate_pilot.py", repo / "src/prompts/baseline_v1.py",
             repo / "src/prompts/astra_medium_pilot_v1.py"]
    summary["source_sha256"] = {str(p.relative_to(repo)): hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in paths}
    (EXP / "results/runtime_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "artifact_checks"}, indent=2))
    if not summary["all_checks_passed"]:
        raise SystemExit("Runtime comparability checks failed; inspect artifact_checks")


if __name__ == "__main__":
    main()
