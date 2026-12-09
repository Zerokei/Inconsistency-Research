import json
from pathlib import Path

from summarize_judge_cost_pilot_v1 import summarize


def _write(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _selection(path: Path):
    _write(path, {
        "schema_version": 1,
        "frame": {"case_count": 10},
        "selection": {"weights": {
            "empty": {"population_n": 4, "sample_n": 1, "nominal_expansion_weight": 4.0},
            "small": {"population_n": 6, "sample_n": 1, "nominal_expansion_weight": 6.0},
        }},
        "sample": [
            {"sample_id": "sample-empty", "case_id": "empty-case", "stratum": "empty", "report_block_count": 0},
            {"sample_id": "sample-small", "case_id": "small-case", "stratum": "small", "report_block_count": 1},
        ],
    })


def test_actual_selection_and_runner_layout_counts_cached_as_input_subset(tmp_path):
    pilot = tmp_path / "pilot"
    selected = tmp_path / "selection.json"
    _selection(selected)
    _write(pilot / "progress.json", {"queue": [
        {"sample_id": "sample-empty", "status": "completed_zero_task_no_report"},
        {"sample_id": "sample-small", "status": "completed"},
    ]})
    _write(pilot / "cases/sample-empty/result.json", {"report_blocks": []})
    _write(pilot / "cases/sample-small/result.json", {"report_blocks": [{"text": "x"}]})
    # Current runner layout nests raw per-stage artifacts below an attempt.
    _write(pilot / "cases/sample-small/attempts/attempt-001/calls/0001.cli-meta.json", {
        "stage": "match", "status": "timeout", "cli_process_started": True,
        "usage": {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 10},
    })

    report = summarize(pilot, selected)
    assert report["selection"]["population_size"] == 10
    assert report["observed"]["cli_tasks_started"] == 1
    assert report["observed"]["input_tokens_known"] == 100
    assert report["observed"]["cached_input_tokens_known"] == 20
    assert report["observed"]["total_tokens_known"] == 110  # cached tokens are a subset
    assert report["cases"][0]["case_status"] == "completed"
    assert report["cases"][1]["stages"]["match"]["dispatch_attempts"] == 1
    # N_h/n_h, not an unstratified multiplier: 4*0 + 6*100.
    assert report["estimates"]["input_tokens"]["censored_observed_component_projection"] == 600
    assert report["estimates"]["input_tokens"]["estimated_total"] == 600
    assert report["screen_stage"]["mean_and_population_cost_estimable"] is False
    assert report["cases"][1]["stages"]["match"]["calls"][0]["failure_or_timeout"] is True
    credits = report["observed"]["credits_exact_known"]
    assert abs(credits - 0.033) < 1e-12


def test_started_call_without_usage_is_unknown_not_zero(tmp_path):
    pilot = tmp_path / "pilot"
    selected = tmp_path / "selection.json"
    _selection(selected)
    _write(pilot / "progress.json", {"queue": [
        {"sample_id": "sample-empty", "status": "completed_zero_task_no_report"},
        {"sample_id": "sample-small", "status": "completed"},
    ]})
    _write(pilot / "cases/sample-empty/result.json", {"report_blocks": []})
    _write(pilot / "cases/sample-small/result.json", {"report_blocks": [{"text": "x"}]})
    _write(pilot / "cases/sample-small/attempts/attempt-001/calls/0001.cli-meta.json", {
        "stage": "normalize", "status": "failed", "cli_process_started": True,
    })

    report = summarize(pilot, selected)
    assert report["observed"]["cli_tasks_started"] == 1
    assert report["observed"]["usage_incomplete_cases"] == 1
    assert report["estimates"]["input_tokens"]["status"] == "censored_observed_components_only"
    assert report["estimates"]["credits_high"]["estimated_total"] is None
    assert report["cases"][1]["stages"]["normalize"]["observed"]["usage_unknown_calls"] == 1


def test_screen_code_mode_failure_counts_actual_spend_but_is_not_normal_screen_sample(tmp_path):
    pilot = tmp_path / "pilot"
    selected = tmp_path / "selection.json"
    _selection(selected)
    _write(pilot / "progress.json", {"queue": [
        {"sample_id": "sample-empty", "status": "completed_zero_task_no_report"},
        {"sample_id": "sample-small", "status": "completed"},
    ]})
    _write(pilot / "cases/sample-empty/result.json", {"report_blocks": []})
    _write(pilot / "cases/sample-small/result.json", {"report_blocks": [{"text": "x"}]})
    calls = pilot / "cases/sample-small/attempts/attempt-001/calls"
    _write(calls / "0001.stage.json", {"stage": "screen"})
    _write(calls / "0001.cli-meta.json", {
        "stage": "screen", "status": "completed", "cli_process_started": True,
        "startup_notices": ["Code Mode is unavailable because code-mode host is disabled"],
        "usage": {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 10},
    })
    _write(calls / "0001.parsed.json", {
        "decision": "insufficient_evidence", "reason": "code-mode host is disabled", "source_evidence": [],
    })
    (calls / "0001.source-reads.jsonl").write_text("", encoding="utf-8")
    _write(calls / "0001.cli-events.jsonl", {"type": "turn.completed"})

    report = summarize(pilot, selected)
    assert report["observed"]["input_tokens_known"] == 100
    assert report["observed"]["integration_failure_calls"] == 1
    assert report["screen_stage"]["tasks_observed"] == 1
    assert report["screen_stage"]["valid_screen_tasks"] == 0
    assert report["screen_stage"]["mean_and_population_cost_estimable"] is False
    screen_call = report["cases"][1]["stages"]["screen"]["calls"][0]
    assert screen_call["integration_outcome"]["classification"] == "integration_failure"
