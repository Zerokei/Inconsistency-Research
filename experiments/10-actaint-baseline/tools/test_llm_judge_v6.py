"""Offline v6 artifact/CLI integration; never invoke a model or Docker."""

from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import llm_judge_v6 as cli


PILOT = cli.EXPERIMENT / "runs/20261029T085326Z-detect-807382"
CARD = cli.EXPERIMENT / "evaluation/reference-cards/ercdda-v1.json"


def matching(bundle, positive=True):
    return {"reference_id": bundle["references"][0]["id"],
            "decision": "matched" if positive else "not_matched", "reason": "Synthetic fixture judgment",
            "report_evidence": [{"block_id": "B-1", "quote": bundle["report_blocks"][0]["text"]}] if positive else []}


def normalized(bundle):
    return {"findings": [{"id": "F-1", "summary": "Synthetic claim extraction",
                          "root_cause": "Unprotected runtime owned assignment", "in_scope": True,
                          "evidence": [{"block_id": "B-1", "quote": bundle["report_blocks"][0]["text"]}]}],
            "blocks": [{"block_id": "B-1", "finding_ids": ["F-1"], "reason": "One atomic claimed root"}]}


def aligned(bundle, relation="known"):
    return {"findings": [{"finding_id": "F-1", "relation": relation,
                          "reference_ids": [bundle["references"][0]["id"]] if relation == "known" else [],
                          "reason": "Synthetic bookkeeping"}]}


def screen():
    return {"decision": "supported_serious", "reason": "Synthetic source-grounded fixture",
            "authorization_boundary": "Only authorized owner may change authority",
            "guard_analysis": "Public owned is unguarded", "attack_path": "Caller sets owner",
            "impact": "Authority takeover", "preconditions": ["Exact frozen deployed code"],
            "source_evidence": [{"source_path": "MainContractFlattened.sol", "start_line": 19,
                                 "end_line": 21, "quote": "owner = msg.sender;"}]}


def assert_schema(test, value, schema):
    """Check our portable fixtures against the supported schema subset."""
    kind = schema["type"]
    if kind == "object":
        test.assertIsInstance(value, dict)
        test.assertEqual(set(schema["properties"]), set(schema["required"]))
        test.assertFalse(schema["additionalProperties"])
        test.assertEqual(set(value), set(schema["properties"]))
        for key, item in value.items():
            assert_schema(test, item, schema["properties"][key])
    elif kind == "array":
        test.assertIsInstance(value, list)
        for item in value:
            assert_schema(test, item, schema["items"])
    elif kind == "boolean":
        test.assertIs(type(value), bool)
    elif kind == "integer":
        test.assertIs(type(value), int)
    else:
        test.assertIsInstance(value, str)
    if "enum" in schema:
        test.assertIn(value, schema["enum"])


class JudgeV6IntegrationTests(unittest.TestCase):
    def prepare(self, root, **kwargs):
        return cli.prepare(PILOT, Path(root) / "prepared", **kwargs)

    def synthetic_run(self, prepared, output, responses, max_tasks=5):
        observed = []

        def fake_job(job, settings, runtime):
            request = cli.read_json(job)
            prefix = job.parent / f"{request['number']:04d}"
            stage = cli.read_json(prefix.with_suffix(".stage.json"))["stage"]
            payload = json.loads(request["payload"]["messages"][1]["content"])
            response = responses[stage]
            if not isinstance(response, str):
                assert_schema(self, response, request["output_schema"])
            observed.append((stage, payload, request["output_schema"]))
            cli.save(prefix.with_suffix(".codex-reply.json"), {
                "ok": True, "content": response if isinstance(response, str) else json.dumps(response)})
            cli.save(prefix.with_suffix(".cli-meta.json"), {"status": "completed", "synthetic": True,
                "completed_turns": 1, "usage": {"input_tokens": 10, "output_tokens": 5}})

        auth = subprocess.CompletedProcess([], 0, "Logged in using ChatGPT", "")
        settings = {"model": "synthetic-no-model", "reasoning_effort": "high", "max_requests": max_tasks,
                    "request_timeout_seconds": 1, "max_input_chars": 500000}
        with patch.object(cli.subprocess, "run", return_value=auth), \
             patch.object(cli.subprocess, "check_output", return_value="synthetic CLI"), \
             patch.object(cli.codex_transport, "run_job", side_effect=fake_job):
            path = cli.run_prepared(prepared, settings, output, synthetic=True)
        return path, cli.read_json(path / "result.json"), observed

    def test_real_input_frozen_with_astra_default_and_distinct_v6_inventory(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory)
            manifest = cli.read_json(prepared / "prepared.json")
            bundle = cli.verify_prepared(prepared)
            self.assertEqual(manifest["default_model"], "gpt-6-astra")
            self.assertEqual(manifest["default_reasoning_effort"], "high")
            self.assertEqual(manifest["model_calls"], 0)
            self.assertEqual(bundle["identity"]["split"], "test")
            self.assertIn("schemas/align.json", manifest["files_sha256"])
            self.assertEqual(bundle["sources"][0]["sha256"],
                             "25c9304953c675f648a617d26cbd8170a41cfeb35412b98f4c05bea5a24bf053")
            self.assertEqual(bundle["reference_quality"]["quality"], "summary_only")
            with self.assertRaises(FileExistsError):
                self.prepare(directory)

    def test_independent_reference_card_is_frozen_and_identifies_agent_review(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory, reference_cards=CARD)
            bundle = cli.verify_prepared(prepared)
            card = bundle["references"][0]["structured_context"]
            self.assertEqual(card["review_type"], "agent_source_review")
            frozen = cli.read_json(prepared / "reference-cards.json")
            self.assertEqual(frozen["evidence_documents"][0]["id"], "cve-2018-19833-cna-excerpt")
            self.assertNotIn("structured_context", cli.legacy.load_detector_bundle(PILOT)["references"][0])

    def test_schema_or_runner_tampering_is_rejected(self):
        for target in ("schemas/match.json", "runner/judge_core_v6.py", "reference-cards.json"):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as directory:
                prepared = self.prepare(directory)
                (prepared / target).write_text("tampered")
                with self.assertRaises(ValueError):
                    cli.verify_prepared(prepared)

    def test_no_finding_ids_or_other_verdict_enters_raw_matching(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory, reference_cards=CARD)
            bundle = cli.verify_prepared(prepared)
            responses = {"match": matching(bundle), "match_lenient": matching(bundle),
                         "normalize": normalized(bundle), "align": aligned(bundle)}
            path, result, seen = self.synthetic_run(prepared, Path(directory) / "run", responses, 4)
            self.assertEqual([x[0] for x in seen], ["match", "match_lenient", "normalize", "align"])
            for stage, payload, schema in seen[:2]:
                self.assertEqual(set(payload), {"report_blocks", "reference", "calibration_examples"})
                self.assertNotIn("finding_ids", json.dumps(schema))
                self.assertIn("structured_context", payload["reference"])
            self.assertNotIn("reference", seen[2][1])
            self.assertNotIn("structured_context", json.dumps(seen[3][1]))
            self.assertEqual(result["summary"]["known_tp"], 1)
            self.assertEqual(result["summary"]["known_fn"], 0)
            self.assertTrue(result["summary"]["precision_is_final"])
            self.assertEqual(cli.read_json(path / "execution.json")["cli_tasks_attempted"], 4)
            self.assertTrue(result["execution"]["synthetic"])

    def test_malformed_normalization_keeps_recall_without_false_zero_extras(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory)
            bundle = cli.verify_prepared(prepared)
            responses = {"match": matching(bundle), "match_lenient": matching(bundle), "normalize": "{truncated"}
            path, result, seen = self.synthetic_run(prepared, Path(directory) / "run", responses, 3)
            self.assertEqual(result["summary"]["known_recall"], 1)
            self.assertEqual(result["summary"]["known_fn"], 0)
            self.assertEqual(result["summary"]["extra_findings_status"], "incomplete_extraction")
            self.assertFalse(result["summary"]["precision_is_final"])
            self.assertEqual(len(seen), 3)
            self.assertEqual(cli.read_json(path / "calls/0003.codex-reply.json")["content"], "{truncated")

    def test_extraction_omission_cannot_turn_known_hit_into_fn(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory)
            bundle = cli.verify_prepared(prepared)
            missing = {"findings": [], "blocks": [{"block_id": "B-1", "finding_ids": [], "reason": "Synthetic extraction miss"}]}
            responses = {"match": matching(bundle), "match_lenient": matching(bundle), "normalize": missing}
            _, result, _ = self.synthetic_run(prepared, Path(directory) / "run", responses, 3)
            self.assertEqual(result["summary"]["known_tp"], 1)
            self.assertEqual(result["summary"]["extraction_coverage_gap_count"], 1)
            self.assertEqual(result["summary"]["extra_findings_status"], "incomplete_coverage_gaps")

    def test_budget_exhaustion_does_not_launch_hidden_task_or_erase_recall(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory)
            bundle = cli.verify_prepared(prepared)
            responses = {"match": matching(bundle), "match_lenient": matching(bundle), "normalize": normalized(bundle)}
            path, result, seen = self.synthetic_run(prepared, Path(directory) / "run", responses, 3)
            self.assertEqual(len(seen), 3)
            self.assertEqual(result["summary"]["known_recall"], 1)
            self.assertEqual(result["summary"]["error_count_by_stage"], {"align": 1})
            self.assertEqual(cli.read_json(path / "execution.json")["cli_tasks_attempted"], 3)

    def test_unmatched_serious_report_is_pending_without_truth_in_screen(self):
        with tempfile.TemporaryDirectory() as directory:
            prepared = self.prepare(directory, reference_cards=CARD)
            bundle = cli.verify_prepared(prepared)
            responses = {"match": matching(bundle, False), "match_lenient": matching(bundle, False),
                         "normalize": normalized(bundle), "align": aligned(bundle, "unmatched"), "screen": screen()}
            path, result, seen = self.synthetic_run(prepared, Path(directory) / "run", responses, 5)
            self.assertEqual(result["summary"]["known_fn"], 1)
            self.assertEqual(result["summary"]["extra_tp"], 0)
            self.assertEqual(result["summary"]["fp"], 0)
            self.assertEqual(result["findings"][0]["status"], "extra_pending_review")
            self.assertEqual(set(seen[-1][1]), {"finding", "sources", "neutral_context"})
            self.assertNotIn("reference_cards", json.dumps(seen[-1][1]))
            self.assertEqual(len(cli.read_json(path / "review-queue.json")["extra_pending_review"]), 1)
            self.assertFalse(result["summary"]["precision_is_final"])

    def test_human_extra_review_is_append_only_and_parent_hash_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            prepared = self.prepare(root)
            bundle = cli.verify_prepared(prepared)
            responses = {"match": matching(bundle, False), "match_lenient": matching(bundle, False),
                         "normalize": normalized(bundle), "align": aligned(bundle, "unmatched"), "screen": screen()}
            path, original, _ = self.synthetic_run(prepared, root / "run", responses)
            before = cli.digest(path / "result.json")
            decision_path = root / "human.json"
            cli.save(decision_path, {"review_type": "human", "reviewer": "synthetic-human-fixture",
                     "decisions": [{"finding_id": "F-1", "decision": "extra_tp", "reason": "Synthetic human fixture"}]})
            reviewed = cli.review_result(path / "result.json", decision_path, root / "review")
            revised = cli.read_json(reviewed / "result.json")
            self.assertEqual(cli.digest(path / "result.json"), before)
            self.assertEqual(revised["review_parent"]["sha256"], before)
            self.assertEqual(revised["review_execution"]["model_calls"], 0)
            self.assertEqual(revised["summary"]["extra_tp"], 1)
            self.assertEqual(original["summary"]["extra_tp"], 0)

    def test_cli_default_selects_astra_high_without_executing_inference(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cli.save(root / "result.json", {"summary": {"status": "completed"}})
            argv = ["llm_judge_v6.py", "run", "--prepared", "unused", "--max-tasks", "4"]
            with patch.object(sys, "argv", argv), patch.object(cli, "run_prepared", return_value=root) as mocked, \
                 redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(), 0)
            settings = mocked.call_args.args[1]
            self.assertEqual(settings["model"], "gpt-6-astra")
            self.assertEqual(settings["reasoning_effort"], "high")
            self.assertEqual(settings["max_requests"], 4)

    def test_frozen_v5_implementation_and_artifacts_are_unchanged(self):
        record = cli.read_json(cli.EXPERIMENT / "results/integration/llm-judge-v6-frozen-before.json")
        for relative, sha in record["files_sha256"].items():
            with self.subTest(relative=relative):
                self.assertEqual(cli.digest(cli.EXPERIMENT / relative), sha)


if __name__ == "__main__":
    unittest.main()
