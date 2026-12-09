import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest


MODULE_PATH = Path(__file__).with_name("watch_retry_detection.py")
sys.path.insert(0, str(MODULE_PATH.parent))
SPEC = importlib.util.spec_from_file_location("watch_retry_detection", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class RetryWatcherAccountingTests(unittest.TestCase):
    def test_counts_started_calls_separately_from_attempts(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            calls = run / "roots/root-00000000000000000000/detect/output/calls"
            calls.mkdir(parents=True)
            (calls / "0001.cli-meta.json").write_text(json.dumps({"cli_process_started": True}))
            (calls / "0002.cli-meta.json").write_text(json.dumps({"cli_process_started": False}))
            (calls / "0003.cli-meta.json").write_text(json.dumps({"status": "legacy"}))
            (calls / "0001.codex-job.json").write_text("{}")
            (calls / "0002.codex-job.json").write_text("{}")
            metrics = MODULE._calls_metrics(run)
            self.assertEqual(metrics["cli_meta_records"], 3)
            self.assertEqual(metrics["cli_processes_started_true"], 1)
            self.assertEqual(metrics["cli_processes_not_started"], 1)
            self.assertEqual(metrics["cli_processes_started_unknown"], 1)
            self.assertEqual(metrics["cli_processes_started_conservative"], 2)
            self.assertEqual(metrics["cli_request_attempts"], 2)
            self.assertFalse(metrics["all_observed_started_flags_true"])

    def test_raw_summary_counts_started_cli_and_preserves_attempts(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            calls = run / "roots/root-00000000000000000000/detect/output/calls"
            calls.mkdir(parents=True)
            (calls / "1.cli-meta.json").write_text(json.dumps({"cli_process_started": False}))
            (calls / "1.codex-job.json").write_text("{}")
            metrics = MODULE._calls_metrics(run)
            report = {
                "summary": {"actual_cli_tasks": 1},
                "case_results_host_only": [{"cli_tasks": 1, "roots": [{
                    "root_id": "root-00000000000000000000", "model_tasks_used_batch_record": 0,
                    "actual_cli_task_artifact_count": 1,
                }]}],
            }
            MODULE.apply_actual_task_accounting(report, metrics)
            root = report["case_results_host_only"][0]["roots"][0]
            self.assertEqual(report["summary"]["actual_cli_tasks"], 0)
            self.assertEqual(root["actual_cli_task_artifact_count"], 0)
            self.assertEqual(root["cli_meta_record_count"], 1)
            self.assertEqual(root["cli_request_attempt_count"], 1)
            self.assertEqual(report["case_results_host_only"][0]["cli_meta_records"], 1)


if __name__ == "__main__":
    unittest.main()
