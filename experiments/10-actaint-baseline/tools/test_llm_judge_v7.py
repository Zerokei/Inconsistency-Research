"""Offline v7 runner integration tests; every model/CLI response is synthetic."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import copy
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
import llm_judge_v7 as cli


PILOT = cli.EXPERIMENT / "runs/20261029T085326Z-detect-807382"
PILOT_CASE = "dc-eth-0x9b481067ef9773d52efd0fb5b665a5dc0c8e1a68-01-report"
DATA_ROOT = cli.EXPERIMENT.parents[1] / "datasets"


class JudgeV7RunnerIntegrationTests(unittest.TestCase):
    def prepare(self, directory: str | Path, statuses=("source_checked", "human_reviewed")) -> Path:
        return cli.prepare(PILOT, Path(directory) / "prepared",
                           accepted_review_statuses=list(statuses))

    def test_prepare_uses_new_description_and_narrow_structured_reference(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory)
            bundle = cli.verify_prepared(prepared)
            current = json.loads((DATA_ROOT / "test_cases" / PILOT_CASE / "description/case.json").read_text())
            expected = current["evaluation_reference"]["findings"][0]
            self.assertEqual(bundle["references"][0]["id"], expected["id"])
            self.assertEqual(bundle["references"][0]["description"], expected["description"])
            self.assertIn("structured_context", bundle["references"][0])
            self.assertEqual(set(bundle["references"][0]), {"id", "description", "structured_context"})
            self.assertEqual(bundle["references"][0]["structured_context"]["locations"][0]["path"],
                             "MainContractFlattened.sol")
            serialized = json.dumps(bundle["references"], ensure_ascii=False)
            for forbidden in ("reviewed_content_sha256", "review_status", "reviewer", "ground_truth", "OLD SUMMARY"):
                self.assertNotIn(forbidden, serialized)
            self.assertEqual(bundle["gt_readiness"]["status"], "ready")
            self.assertEqual(cli.read_json(prepared / "prepared.json")["model_calls"], 0)
            self.assertFalse((prepared / "reference-cards.json").exists())

    def test_frozen_prepared_bundle_verifies_from_moved_runner_outside_repository(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory)
            moved = Path(directory) / "moved" / "prepared-v7"
            moved.parent.mkdir()
            shutil.copytree(prepared, moved)
            self.assertTrue((moved / "runner" / cli.HELPER_FILENAME).is_file())
            completed = subprocess.run(
                [sys.executable, str(moved / "runner/llm_judge_v7.py"), "verify",
                 "--prepared", str(moved)],
                cwd=Path(directory), capture_output=True, text=True, check=False,
                env={key: value for key, value in os.environ.items() if key != "PYTHONPATH"},
            )
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            result = json.loads(completed.stdout.strip().splitlines()[-1])
            self.assertEqual(result["status"], "verified")
            self.assertEqual(result["gt_readiness"]["accepted"], 1)
            self.assertEqual(result["model_calls"], 0)

    def test_bundle_reference_tampering_fails_even_when_prepared_file_hash_is_recomputed(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory)
            bundle_path = prepared / "bundle.json"
            bundle = cli.read_json(bundle_path)
            bundle["references"][0]["description"] = "tampered reference that is not in the frozen snapshot"
            cli.save(bundle_path, bundle)
            prepared_manifest = cli.read_json(prepared / "prepared.json")
            prepared_manifest["files_sha256"]["bundle.json"] = cli.digest(bundle_path)
            cli.save(prepared / "prepared.json", prepared_manifest)
            with self.assertRaisesRegex(ValueError, "differs from reference snapshot"):
                cli.verify_prepared(prepared)

    def test_reference_snapshot_verification_never_reads_live_dataset_files(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory)
            bundle = cli.read_json(prepared / "bundle.json")
            snapshot = cli.read_json(prepared / "reference-snapshot.json")
            original_read_bytes = Path.read_bytes
            original_read_text = Path.read_text

            def guarded(path: Path, original, *args, **kwargs):
                try:
                    path.resolve().relative_to(DATA_ROOT.resolve())
                except ValueError:
                    pass
                else:
                    raise AssertionError(f"Verification read mutable dataset file: {path}")
                return original(path, *args, **kwargs)

            with patch.object(Path, "read_bytes", lambda path, *a, **kw: guarded(path, original_read_bytes, *a, **kw)), \
                 patch.object(Path, "read_text", lambda path, *a, **kw: guarded(path, original_read_text, *a, **kw)):
                verified = cli.verify_reference_snapshot(bundle, snapshot)
                self.assertEqual(verified["references"], bundle["references"])
                full = cli.verify_prepared(prepared)
                self.assertEqual(full["gt_readiness"], bundle["gt_readiness"])

    def test_unaccepted_agent_reference_runs_zero_tasks_and_stays_out_of_fp_fn_precision(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory, statuses=("human_reviewed",))
            bundle = cli.verify_prepared(prepared)
            self.assertEqual(bundle["references"], [])
            self.assertEqual(bundle["gt_readiness"]["status"], "not_ready")
            self.assertEqual(bundle["gt_readiness"]["accepted"], 0)
            self.assertEqual(bundle["gt_readiness"]["withheld"], 1)
            settings = {"model": "synthetic-no-model", "reasoning_effort": "high", "max_requests": 3,
                        "request_timeout_seconds": 1, "max_input_chars": 100000}
            out = Path(directory) / "run-no-admitted-reference"
            with patch.object(cli.subprocess, "run", side_effect=AssertionError("auth must not run")), \
                 patch.object(cli.subprocess, "check_output", side_effect=AssertionError("Codex must not run")), \
                 patch.object(cli.codex_transport, "run_job", side_effect=AssertionError("no model task expected")):
                result_dir = cli.run_prepared(prepared, settings, out, synthetic=True)
            result = cli.read_json(result_dir / "result.json")
            execution = cli.read_json(result_dir / "execution.json")
            queue = cli.read_json(result_dir / "gt-readiness.json")
            self.assertEqual(execution["cli_tasks_attempted"], 0)
            self.assertEqual(result["gt_readiness_status"], "not_ready")
            self.assertIsNone(result["summary"]["known_fn"])
            self.assertEqual(result["summary"]["fp"], 0)
            self.assertIsNone(result["summary"]["precision"])
            self.assertEqual(result["summary"]["precision_status"], "withheld_by_gt_readiness")
            self.assertFalse(queue["withheld_are_detector_errors"])
            self.assertEqual(queue["reference_registry"][0]["review_status"], "source_checked")

    def test_synthetic_schema_constrained_flow_sends_only_new_reference(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory)
            bundle = cli.verify_prepared(prepared)
            new_description = bundle["references"][0]["description"]
            observed = []

            def synthetic_job(job: Path, settings: dict, runtime: Path) -> None:
                request = cli.read_json(job)
                number = request["number"]
                prefix = job.parent / f"{number:04d}"
                stage = cli.read_json(prefix.with_suffix(".stage.json"))["stage"]
                payload = json.loads(request["payload"]["messages"][1]["content"])
                self.assertTrue(request.get("output_schema"))
                observed.append((stage, copy.deepcopy(payload)))
                if stage in {"match", "match_lenient"}:
                    self.assertEqual(set(payload), {"report_blocks", "reference", "calibration_examples"})
                    self.assertEqual(set(payload["reference"]), {"id", "description", "structured_context"})
                    self.assertEqual(payload["reference"]["description"], new_description)
                    self.assertNotIn("reference_registry", payload)
                    self.assertNotIn("gt_readiness", payload)
                    report = payload["report_blocks"][0]
                    answer = {"reference_id": payload["reference"]["id"], "decision": "matched",
                              "reason": "Synthetic integration fixture identifies the same root cause.",
                              "report_evidence": [{"block_id": report["id"], "quote": report["text"]}]}
                elif stage == "normalize":
                    self.assertEqual(set(payload), {"report_blocks"})
                    block = payload["report_blocks"][0]
                    answer = {"findings": [{"id": "F-1", "summary": "Synthetic pilot claim.",
                                             "root_cause": "Synthetic authorization root cause.",
                                             "in_scope": True,
                                             "evidence": [{"block_id": block["id"], "quote": block["text"]}]}],
                              "blocks": [{"block_id": item["id"], "finding_ids": ["F-1"],
                                          "reason": "Synthetic normalization fixture."}
                                         for item in payload["report_blocks"]]}
                elif stage == "align":
                    self.assertEqual(set(payload), {"report_blocks", "findings", "known_matches"})
                    self.assertEqual(payload["findings"][0]["id"], "F-1")
                    answer = {"findings": [{"finding_id": "F-1", "relation": "known",
                                             "reference_ids": [bundle["references"][0]["id"]],
                                             "reason": "Synthetic alignment fixture."}]}
                else:
                    self.fail(f"Unexpected stage in synthetic matched flow: {stage}")
                cli.save(prefix.with_suffix(".codex-reply.json"),
                         {"ok": True, "content": json.dumps(answer, ensure_ascii=False)})
                cli.save(prefix.with_suffix(".cli-meta.json"), {
                    "status": "completed", "synthetic": True, "completed_turns": 1,
                    "usage": {"input_tokens": 1, "output_tokens": 1}})

            auth = subprocess.CompletedProcess([], 0, "Logged in using ChatGPT", "")
            settings = {"model": "synthetic-no-model", "reasoning_effort": "high", "max_requests": 4,
                        "request_timeout_seconds": 1, "max_input_chars": 500000}
            output = Path(directory) / "synthetic-run"
            with patch.object(cli.subprocess, "run", return_value=auth) as auth_check, \
                 patch.object(cli.subprocess, "check_output", return_value="synthetic codex cli") as version_check, \
                 patch.object(cli.codex_transport, "run_job", side_effect=synthetic_job) as jobs:
                result_dir = cli.run_prepared(prepared, settings, output, synthetic=True)
            self.assertEqual([stage for stage, _ in observed],
                             ["match", "match_lenient", "normalize", "align"])
            self.assertEqual(jobs.call_count, 4)
            self.assertEqual(auth_check.call_count, 1)
            self.assertEqual(version_check.call_count, 1)
            prompts = json.dumps([payload for _, payload in observed], ensure_ascii=False)
            self.assertNotIn("ground_truth", prompts)
            self.assertNotIn("reviewed_content_sha256", prompts)
            self.assertNotIn("reference_snapshot", prompts)
            self.assertNotIn("OLD SUMMARY SHOULD NEVER APPEAR", prompts)
            manifest = cli.read_json(result_dir / "manifest.json")
            self.assertTrue(manifest["synthetic"])
            self.assertEqual(cli.read_json(result_dir / "execution.json")["cli_tasks_attempted"], 4)

    def test_prepare_cli_requires_explicit_review_status(self):
        argv = ["llm_judge_v7.py", "prepare", "--detector-run", str(PILOT)]
        with patch.object(sys, "argv", argv), redirect_stderr(io.StringIO()) as stderr, \
             redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                cli.main()
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("--accepted-review-status", stderr.getvalue())

    def test_run_rejects_output_under_prepared_before_any_cli_call(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory)
            settings = {"model": "synthetic", "reasoning_effort": "high", "max_requests": 1,
                        "request_timeout_seconds": 1, "max_input_chars": 500000}
            with patch.object(cli.subprocess, "run", side_effect=AssertionError("must not call CLI")):
                with self.assertRaisesRegex(ValueError, "outside the immutable"):
                    cli.run_prepared(prepared, settings, prepared / "nested-output")
            cli.verify_prepared(prepared)

    def test_portable_runner_requires_output_instead_of_mutating_its_input(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory, statuses=("human_reviewed",))
            completed = subprocess.run(
                [sys.executable, str(prepared / "runner/llm_judge_v7.py"), "run",
                 "--prepared", str(prepared), "--max-tasks", "1"],
                cwd=directory, capture_output=True, text=True, check=False,
                env={key: value for key, value in os.environ.items() if key != "PYTHONPATH"})
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("explicit --output", completed.stderr)
            cli.verify_prepared(prepared)

    def test_portable_review_cannot_write_into_its_frozen_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / "prepared/runner"
            tools.mkdir(parents=True)
            (tools / cli.HELPER_FILENAME).write_text("# frozen helper marker\n")
            result = root / "parent/result.json"
            result.parent.mkdir()
            cli.save(result, {"protocol_id": cli.PROTOCOL_ID})
            with patch.object(cli, "TOOLS", tools):
                with self.assertRaisesRegex(ValueError, "outside the immutable prepared"):
                    cli.review_result(result, root / "unused-decisions.json", root / "prepared/nested-review")


if __name__ == "__main__":
    unittest.main()
