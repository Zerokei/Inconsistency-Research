from __future__ import annotations

import json
from pathlib import Path
import sys


EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP / "tools"))

from common41 import repo_path, sha256_file  # noqa: E402
from run_model import config, validate_output  # noqa: E402


def test_frozen_run_covers_two_projects_and_two_representations() -> None:
    run = config()
    assert run["planned_main_tasks"] == run["max_cli_tasks"] == 4
    assert {(row["task_id"], row["representation"]) for row in run["execution_order"]} == {
        ("project-a", "source"),
        ("project-a", "ir"),
        ("project-b", "source"),
        ("project-b", "ir"),
    }


def test_saved_attempts_are_isolated_complete_and_schema_valid() -> None:
    run = config()
    for row in run["execution_order"]:
        request_path = EXP / f"requests/luna-v1/luna-v1-{row['attempt_id']}.json"
        request = json.loads(request_path.read_text(encoding="utf-8"))
        result = EXP / f"results/raw/{request['request_id']}"
        metadata = json.loads((result / "metadata.json").read_text(encoding="utf-8"))
        parsed = json.loads((result / "parsed.json").read_text(encoding="utf-8"))
        assert metadata["status"] == "ok"
        assert metadata["turn_started"] and metadata["turn_completed"]
        assert metadata["automatic_retries"] == 0
        assert metadata["tool_events"] == []
        assert metadata["errors"] == []
        assert metadata["usage"]["input_tokens"] > 0
        assert metadata["usage"]["output_tokens"] > 0
        assert metadata["request_sha256"] == sha256_file(request_path)
        assert metadata["output_sha256"] == sha256_file(result / "output.txt")
        assert request["input_sha256"] == sha256_file(repo_path(request["input_path"]))
        validate_output(request, parsed)


def test_model_inputs_exclude_experiment_labels_and_findings() -> None:
    run = config()
    forbidden = ("curves-h4", "pooltogether-draw-h2", "ground truth", "finding description")
    for row in run["execution_order"]:
        text = repo_path(row["input"]["path"]).read_text(encoding="utf-8").lower()
        assert all(value not in text for value in forbidden)
