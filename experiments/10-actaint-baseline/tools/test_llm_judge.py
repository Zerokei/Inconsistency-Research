"""Adversarial evaluation checks use synthetic replies; no model or Docker calls."""

import ast
from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import judge_core as core
import judge_calibration as calibration
import llm_judge as cli


CLAIM = "public owned() allows any caller to overwrite owner"
SOURCE = "contract C {\nfunction owned() public {\nowner = msg.sender;\n}\n}\n"
BUNDLE = {
    "case_id": "synthetic", "detector_run_id": "synthetic-run",
    "references": [{"id": "V-1", "description": "SYNTHETIC_KNOWN_ANSWER"}],
    "report_blocks": [{"id": "B-1", "text": CLAIM}],
    "sources": [{"path": "C.sol", "text": SOURCE}], "neutral_context": "Solidity 0.4.24",
}


def extraction():
    return {
        "findings": [{"id": "F-1", "summary": "Ownership takeover", "root_cause": "Missing guard on owned",
                      "in_scope": True, "evidence": [{"block_id": "B-1", "quote": CLAIM}]}],
        "blocks": [{"block_id": "B-1", "finding_ids": ["F-1"], "reason": "Final asserted defect"}],
    }


def match(decision="matched"):
    return {"references": [{"reference_id": "V-1", "decision": decision,
                            "finding_ids": ["F-1"] if decision == "matched" else [], "reason": "Same root cause" if decision == "matched" else "No established match",
                            "report_evidence": [{"finding_id": "F-1", "quote": CLAIM}] if decision == "matched" else []}]}


def screen(decision="supported_serious"):
    return {
        "decision": decision, "reason": "Source-supported analysis",
        "authorization_boundary": "Only an authorized owner may change administrative authority",
        "guard_analysis": "No guard on owned", "attack_path": "External caller invokes owned",
        "impact": "Privileged authority takeover", "preconditions": ["Contract is deployed"],
        "source_evidence": [{"source_path": "C.sol", "start_line": 2, "end_line": 3,
                             "quote": "owner = msg.sender;"}],
    }


def ask_with(decision="matched", screening="supported_serious", observed=None, lenient_decision=None):
    def ask(stage, payload):
        if observed is not None:
            observed.append((stage, deepcopy(payload)))
        auxiliary = lenient_decision or (decision if decision in {"matched", "not_matched"} else "not_matched")
        return {"normalize": extraction(), "match": match(decision),
                "match_lenient": match(auxiliary), "screen": screen(screening)}[stage]
    return ask


def matching_review(decision="matched", rubric="strict", category="equivalent_analysis"):
    row = match(decision if decision != "unresolved" else "not_matched")["references"][0]
    row.update(rubric=rubric, decision=decision, source_evidence=screen()["source_evidence"], category=category)
    return {"reviewer": "synthetic-human", "decisions": [row]}


class JudgeCoreTests(unittest.TestCase):
    def test_known_match_counts_once_without_screening(self):
        calls = []
        result = core.evaluate(BUNDLE, ask_with(observed=calls))
        self.assertEqual([c[0] for c in calls], ["normalize", "match", "match_lenient"])
        self.assertNotIn("SYNTHETIC_KNOWN_ANSWER", json.dumps(calls[0][1]))
        self.assertEqual(result["summary"]["known_tp"], 1)
        self.assertEqual(result["summary"]["known_fn"], 0)
        self.assertEqual(result["summary"]["fp"], 0)

    def test_matching_receives_full_report_and_can_cite_beyond_normalized_excerpt(self):
        data = extraction()
        data["findings"][0]["evidence"][0]["quote"] = "public owned()"
        seen = []
        def ask(stage, payload):
            seen.append((stage, payload))
            return data if stage == "normalize" else match()
        result = core.evaluate(BUNDLE, ask)
        self.assertEqual(result["summary"]["known_tp"], 1)
        self.assertEqual(seen[1][1]["report_blocks"], BUNDLE["report_blocks"])
        self.assertNotIn("status", seen[1][1]["findings"][0])

    def test_matching_cannot_cite_a_report_block_unrelated_to_the_finding(self):
        data = match()
        data["references"][0]["report_evidence"][0]["quote"] = "Unrelated report text"
        blocks = BUNDLE["report_blocks"] + [{"id": "B-2", "text": "Unrelated report text"}]
        with self.assertRaises(ValueError):
            core.validate_matching(data, BUNDLE["references"], extraction()["findings"], blocks)

    def test_unmatched_serious_is_pending_and_gets_no_ground_truth(self):
        calls = []
        result = core.evaluate(BUNDLE, ask_with("not_matched", observed=calls))
        self.assertEqual([c[0] for c in calls], ["normalize", "match", "match_lenient", "screen"])
        self.assertNotIn("SYNTHETIC_KNOWN_ANSWER", json.dumps(calls[-1][1]))
        self.assertEqual(result["summary"]["extra_pending_review"], 1)
        self.assertEqual(result["summary"]["known_tp"], 0)
        self.assertEqual(result["summary"]["known_fn"], 1)
        self.assertEqual(result["summary"]["fp"], 0)
        self.assertIsNone(result["summary"]["adjudicated_precision"])
        self.assertFalse(result["summary"]["precision_is_final"])

    def test_negative_or_uncertain_screens_never_automatically_become_fp(self):
        for verdict, status in core.SCREEN_STATUSES.items():
            with self.subTest(verdict=verdict):
                result = core.evaluate(BUNDLE, ask_with("not_matched", verdict))
                self.assertEqual(result["findings"][0]["status"], status)
                self.assertEqual(result["summary"]["fp"], 0)
                self.assertEqual(result["summary"]["unadjudicated_findings"], 1)

    def test_uncertain_is_not_a_valid_matching_decision(self):
        calls = []
        result = core.evaluate(BUNDLE, ask_with("uncertain", observed=calls))
        self.assertEqual(len(calls), 3)
        self.assertIsNone(result["summary"]["known_recall"])
        self.assertEqual(result["summary"]["known_fn"], 0)
        self.assertEqual(result["findings"][0]["status"], "evaluation_incomplete")
        self.assertIn("matched or not_matched", result["errors"][0]["message"])

    def test_extraction_and_match_failures_do_not_turn_into_fn(self):
        for failing_stage in ("normalize", "match"):
            def ask(stage, payload):
                if stage == failing_stage:
                    raise RuntimeError("Synthetic unavailable model")
                return extraction()
            with self.subTest(stage=failing_stage):
                result = core.evaluate(BUNDLE, ask)
                self.assertEqual(result["summary"]["known_fn"], 0)
                self.assertIsNone(result["summary"]["known_recall"])
                self.assertEqual(result["summary"]["status"], "evaluation_incomplete")

    def test_fabricated_report_quotes_and_missing_blocks_are_rejected(self):
        for mode in ("fabricated", "missing_block"):
            data = extraction()
            if mode == "fabricated":
                data["findings"][0]["evidence"][0]["quote"] = "not in original report"
            else:
                data["blocks"] = []
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                core.validate_extraction(data, BUNDLE["report_blocks"])

    def test_invalid_source_citations_cannot_promote_extra_findings(self):
        for change in ({"source_path": "fixed.sol"}, {"start_line": 99},
                       {"quote": "fabricated code"}, {"start_line": True}):
            data = screen()
            data["source_evidence"][0].update(change)
            def ask(stage, payload):
                return data if stage == "screen" else ask_with("not_matched")(stage, payload)
            with self.subTest(change=change):
                result = core.evaluate(BUNDLE, ask)
                self.assertEqual(result["summary"]["extra_pending_review"], 0)
                self.assertEqual(result["summary"]["evaluation_error_count"], 1)

    def test_duplicate_reports_of_same_gt_count_one_tp(self):
        bundle = deepcopy(BUNDLE)
        data = extraction()
        other = deepcopy(data["findings"][0])
        other.update(id="F-2", root_cause="Ownership clobber in a second report")
        data["findings"].append(other)
        data["blocks"][0]["finding_ids"].append("F-2")
        matches = match()
        matches["references"][0]["finding_ids"].append("F-2")
        matches["references"][0]["report_evidence"].append({"finding_id": "F-2", "quote": CLAIM})
        result = core.evaluate(bundle, lambda stage, payload: data if stage == "normalize" else matches)
        self.assertEqual(result["summary"]["known_tp"], 1)
        self.assertEqual(result["summary"]["adjudicated_precision"], 1)

    def test_one_atomic_finding_cannot_inflate_multiple_known_tps(self):
        bundle = deepcopy(BUNDLE)
        bundle["references"].append({"id": "V-2", "description": "independent root"})
        data = match()
        other = deepcopy(data["references"][0])
        other["reference_id"] = "V-2"
        data["references"].append(other)
        with self.assertRaises(ValueError):
            core.validate_matching(data, bundle["references"], extraction()["findings"])

    def test_completed_empty_report_is_a_known_miss_without_calls(self):
        bundle = deepcopy(BUNDLE)
        bundle["report_blocks"] = []
        result = core.evaluate(bundle, lambda *_: self.fail("No LLM task needed"))
        self.assertEqual(result["summary"]["known_fn"], 1)
        self.assertEqual(result["summary"]["known_recall"], 0)

    def test_unrelated_findings_stay_outside_precision(self):
        data = extraction()
        data["findings"][0]["in_scope"] = False
        result = core.evaluate(BUNDLE, lambda *_: data)
        self.assertEqual(result["summary"]["out_of_scope"], 1)
        self.assertEqual(result["summary"]["fp"], 0)
        self.assertIsNone(result["summary"]["adjudicated_precision"])

    def test_human_review_changes_extra_counts_without_mutating_original_or_recall(self):
        original = core.evaluate(BUNDLE, ask_with("not_matched"))
        for decision in ("extra_tp", "fp", "out_of_scope", "unresolved"):
            review = {"reviewer": "synthetic-human", "decisions": [
                {"finding_id": "F-1", "decision": decision, "reason": "Independent review"}]}
            with self.subTest(decision=decision):
                revised = core.apply_reviews(original, review)
                self.assertEqual(revised["summary"]["known_fn"], 1)
                self.assertEqual(revised["summary"]["known_recall"], 0)
                self.assertEqual(revised["findings"][0]["status"], decision)
                self.assertEqual(original["findings"][0]["status"], "extra_pending_review")
        known = core.evaluate(BUNDLE, ask_with())
        with self.assertRaises(ValueError):
            core.apply_reviews(known, review)


class DualRubricTests(unittest.TestCase):
    def test_independent_calls_receive_same_inputs_without_each_others_verdict(self):
        observed = []
        def ask(stage, payload):
            if stage == "normalize":
                return extraction()
            observed.append((stage, deepcopy(payload)))
            if stage == "match":
                payload["do_not_leak"] = "synthetic strict verdict"
            return match()
        result = core.evaluate(BUNDLE, ask)
        self.assertEqual([stage for stage, _ in observed], ["match", "match_lenient"])
        self.assertEqual(observed[0][1], observed[1][1])
        self.assertNotIn("do_not_leak", observed[1][1])
        self.assertEqual(result["matching_metrics"]["strict"]["recall"], 1)
        self.assertEqual(result["matching_metrics"]["lenient"]["recall"], 1)

    def test_both_disagreement_directions_preserve_primary_scores(self):
        for strict, lenient, kind, known_tp, pending in [
            ("not_matched", "matched", "lenient_only", 0, 1),
            ("matched", "not_matched", "strict_only", 1, 0),
        ]:
            with self.subTest(kind=kind):
                result = core.evaluate(BUNDLE, ask_with(strict, lenient_decision=lenient))
                self.assertEqual(result["disagreements"][0]["kind"], kind)
                self.assertEqual(result["summary"]["known_tp"], known_tp)
                self.assertEqual(result["summary"]["extra_pending_review"], pending)
                self.assertEqual(result["summary"]["disagreements_pending"], 1)
                self.assertFalse(result["summary"]["precision_is_final"])

    def test_different_finding_sets_are_also_reviewable(self):
        data = extraction()
        other = deepcopy(data["findings"][0])
        other.update(id="F-2", root_cause="Another asserted authorization defect")
        data["findings"].append(other)
        data["blocks"][0]["finding_ids"].append("F-2")
        auxiliary = match()
        auxiliary["references"][0]["finding_ids"].append("F-2")
        auxiliary["references"][0]["report_evidence"].append({"finding_id": "F-2", "quote": CLAIM})
        replies = {"normalize": data, "match": match(), "match_lenient": auxiliary, "screen": screen()}
        result = core.evaluate(BUNDLE, lambda stage, _: replies[stage])
        self.assertEqual(result["disagreements"][0]["kind"], "finding_set_difference")
        self.assertEqual(result["summary"]["known_tp"], 1)

    def test_lenient_failure_does_not_erase_successful_strict_score(self):
        def ask(stage, payload):
            if stage == "match_lenient":
                raise RuntimeError("Synthetic auxiliary failure")
            return ask_with()(stage, payload)
        result = core.evaluate(BUNDLE, ask)
        self.assertEqual(result["summary"]["known_recall"], 1)
        self.assertIsNone(result["summary"]["lenient_recall"])
        self.assertEqual(result["disagreements"], [])
        self.assertEqual(result["summary"]["status"], "evaluation_incomplete")

    def test_strict_failure_cannot_be_replaced_by_lenient_hit(self):
        observed = []
        def ask(stage, payload):
            observed.append(stage)
            if stage == "match":
                raise RuntimeError("Synthetic primary failure")
            return ask_with()(stage, payload)
        result = core.evaluate(BUNDLE, ask)
        self.assertEqual(observed, ["normalize", "match", "match_lenient"])
        self.assertIsNone(result["summary"]["known_recall"])
        self.assertEqual(result["summary"]["known_fn"], 0)
        self.assertEqual(result["summary"]["lenient_recall"], 1)
        self.assertEqual(result["summary"]["extra_pending_review"], 0)

    def test_lenient_function_coverage_can_map_one_finding_to_multiple_references(self):
        references = BUNDLE["references"] + [{"id": "V-2", "description": "Different defect in same function"}]
        data = match()
        second = deepcopy(data["references"][0])
        second["reference_id"] = "V-2"
        data["references"].append(second)
        rows = core.validate_matching(data, references, extraction()["findings"], BUNDLE["report_blocks"], "lenient")
        self.assertEqual(core.reference_metrics(rows)["detected"], 2)
        with self.assertRaises(ValueError):
            core.validate_matching(data, references, extraction()["findings"], BUNDLE["report_blocks"], "strict")

    def test_source_grounded_equivalent_analysis_review_keeps_raw_scores(self):
        original = core.evaluate(BUNDLE, ask_with("not_matched", lenient_decision="matched"))
        revised = calibration.apply_matching_reviews(original, matching_review())
        self.assertEqual(original["summary"]["known_fn"], 1)
        self.assertEqual(revised["matching_metrics"]["strict_raw"]["recall"], 0)
        self.assertEqual(revised["matching_metrics"]["strict"]["recall"], 1)
        self.assertEqual(revised["summary"]["known_tp"], 1)
        self.assertEqual(revised["summary"]["extra_pending_review"], 0)
        self.assertEqual(revised["summary"]["extra_tp"], 0)
        self.assertEqual(revised["disagreements"][0]["kind"], "lenient_only")
        self.assertEqual(revised["disagreements"][0]["review_status"], "reviewed")

    def test_review_can_confirm_a_legitimate_strict_only_difference(self):
        original = core.evaluate(BUNDLE, ask_with("matched", lenient_decision="not_matched"))
        review = matching_review("not_matched", "lenient", "cross_function_reporting")
        revised = calibration.apply_matching_reviews(original, review)
        self.assertEqual(revised["matching_metrics"]["strict"]["recall"], 1)
        self.assertEqual(revised["matching_metrics"]["lenient"]["recall"], 0)
        self.assertEqual(revised["disagreements"][0]["review_status"], "reviewed")

    def test_matching_review_rejects_invalid_source_quotes_and_duplicates(self):
        result = core.evaluate(BUNDLE, ask_with("not_matched", lenient_decision="matched"))
        bad = matching_review()
        bad["decisions"][0]["source_evidence"][0]["quote"] = "fabricated source"
        with self.assertRaises(ValueError):
            calibration.apply_matching_reviews(result, bad)
        duplicate = matching_review()
        duplicate["decisions"].append(deepcopy(duplicate["decisions"][0]))
        with self.assertRaises(ValueError):
            calibration.apply_matching_reviews(result, duplicate)

    def test_gt_issue_stays_unresolved_without_changing_reference_denominator(self):
        result = core.evaluate(BUNDLE, ask_with("not_matched", lenient_decision="matched"))
        revised = calibration.apply_matching_reviews(result, matching_review("unresolved", category="gt_issue"))
        self.assertEqual(revised["summary"]["known_reference_total"], 1)
        self.assertIsNone(revised["summary"]["known_recall"])
        self.assertEqual(revised["disagreements"][0]["review_status"], "unresolved")
        with self.assertRaises(ValueError):
            core.apply_reviews(revised, {"reviewer": "synthetic-human", "decisions": [
                {"finding_id": "F-1", "decision": "extra_tp", "reason": "cannot bypass unresolved matching"}]})

    def test_reclassifying_a_known_hit_to_unmatched_requires_screening(self):
        result = core.evaluate(BUNDLE, ask_with())
        revised = calibration.apply_matching_reviews(result, matching_review("not_matched", category="judge_misjudgment"))
        self.assertEqual(revised["summary"]["known_fn"], 1)
        self.assertEqual(revised["summary"]["screening_required"], 1)
        self.assertEqual(revised["summary"]["fp"], 0)
        self.assertEqual(revised["disagreements"][0]["kind"], "lenient_only")
        self.assertEqual(revised["disagreements"][0]["origin"], "human_review")
        self.assertEqual(revised["disagreements"][0]["review_status"], "reviewed")

    def test_extra_true_finding_reclassified_as_known_is_not_counted_twice(self):
        result = core.evaluate(BUNDLE, ask_with("not_matched", lenient_decision="matched"))
        result = core.apply_reviews(result, {"reviewer": "synthetic-human", "decisions": [
            {"finding_id": "F-1", "decision": "extra_tp", "reason": "initial independent review"}]})
        revised = calibration.apply_matching_reviews(result, matching_review())
        self.assertEqual(revised["summary"]["known_tp"], 1)
        self.assertEqual(revised["summary"]["extra_tp"], 0)
        self.assertEqual(len(revised["review_history"]), 1)

    def test_only_resolved_human_matching_reviews_export_as_new_version_examples(self):
        base = {"schema_version": 1, "version": "empty", "examples": []}
        result = core.evaluate(BUNDLE, ask_with("not_matched", lenient_decision="matched"))
        with self.assertRaises(ValueError):
            calibration.export_examples(result, "a" * 64, base, "v2")
        revised = calibration.apply_matching_reviews(result, matching_review())
        library = calibration.export_examples(revised, "a" * 64, base, "v2")
        self.assertEqual(base["examples"], [])
        self.assertEqual(library["version"], "v2")
        self.assertEqual(library["examples"][0]["rubric"], "strict")
        self.assertEqual(library["examples"][0]["review_result_sha256"], "a" * 64)
        self.assertEqual(library["examples"][0]["source_evidence"], screen()["source_evidence"])
        with self.assertRaises(ValueError):
            calibration.export_examples(revised, "a" * 64, base, "empty")
        unresolved = calibration.apply_matching_reviews(result, matching_review("unresolved", category="gt_issue"))
        with self.assertRaises(ValueError):
            calibration.export_examples(unresolved, "a" * 64, base, "v2")


class JudgeIntegrationTests(unittest.TestCase):
    def test_export_command_creates_new_example_version_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = core.evaluate(BUNDLE, ask_with("not_matched", lenient_decision="matched"))
            result = calibration.apply_matching_reviews(result, matching_review())
            reviewed, output = root / "reviewed.json", root / "examples-v2.json"
            cli.save(reviewed, result)
            arguments = ["llm_judge.py", "export-examples", "--evaluation", str(reviewed),
                         "--version", "human-v2", "--output", str(output)]
            with patch.object(sys, "argv", arguments), redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(), 0)
            self.assertEqual(cli.read_json(output)["version"], "human-v2")
            self.assertEqual(len(cli.read_json(output)["examples"]), 1)
            before = cli.digest(output)
            with patch.object(sys, "argv", arguments), redirect_stdout(io.StringIO()), self.assertRaises(FileExistsError):
                cli.main()
            self.assertEqual(cli.digest(output), before)

    def test_original_lenient_rubric_is_preserved_verbatim(self):
        source = cli.EXPERIMENT.parent / "_shared/src/prompts/baseline_v1.py"
        assignment = next(node for node in ast.parse(source.read_text()).body
                          if isinstance(node, ast.Assign)
                          and any(isinstance(target, ast.Name) and target.id == "LENIENT_JUDGE_PROMPT"
                                  for target in node.targets))
        original = ast.literal_eval(assignment.value)
        self.assertEqual((cli.PROMPTS / "legacy-lenient-v1.txt").read_text(), original)
        self.assertTrue((cli.PROMPTS / cli.STAGES["match_lenient"]).read_text().startswith(original))

    def test_calibration_examples_are_frozen_and_only_supplied_to_their_rubric(self):
        base = {"schema_version": 1, "version": "empty", "examples": []}
        result = core.evaluate(BUNDLE, ask_with("not_matched", lenient_decision="matched"))
        result = calibration.apply_matching_reviews(result, matching_review())
        library = calibration.export_examples(result, "a" * 64, base, "human-v2")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            examples = root / "examples.json"
            cli.save(examples, library)
            prepared = cli.prepare(cli.EXPERIMENT / "runs/20261029T085326Z-detect-807382", root / "prepared", examples)
            frozen = cli.verify_prepared(prepared)
            self.assertEqual(frozen["calibration"]["sha256"], cli.digest(examples))
            self.assertEqual(frozen["calibration"]["version"], "human-v2")
            cli.save(examples, base)  # Later edits do not modify the prepared snapshot.
            self.assertEqual(cli.verify_prepared(prepared)["calibration"]["examples"], library["examples"])
        bundle = deepcopy(BUNDLE)
        bundle["calibration"] = {"version": "human-v2", "examples": library["examples"]}
        seen = []
        core.evaluate(bundle, ask_with(observed=seen))
        self.assertNotIn("calibration_examples", seen[0][1])
        self.assertEqual(seen[1][1]["calibration_examples"], library["examples"])
        self.assertEqual(seen[2][1]["calibration_examples"], [])

    def test_matching_review_artifacts_preserve_parent_and_raw_scores(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = core.evaluate(BUNDLE, ask_with("not_matched", lenient_decision="matched"))
            parent, decisions = root / "result.json", root / "decisions.json"
            cli.save(parent, original)
            cli.save(decisions, matching_review())
            before = cli.digest(parent)
            output = cli.review_matches(parent, decisions, root / "review")
            revised = cli.read_json(output / "result.json")
            self.assertEqual(cli.digest(parent), before)
            self.assertEqual(revised["review_parent"]["sha256"], before)
            self.assertEqual(revised["review_execution"]["model_calls"], 0)
            self.assertEqual(revised["matching_metrics"]["strict_raw"]["recall"], 0)
            self.assertEqual(revised["matching_metrics"]["strict"]["recall"], 1)
            self.assertEqual(cli.read_json(output / "matching-disagreements.json")["disagreements"][0]["review_status"], "reviewed")

    def test_legacy_strict_rubric_is_reused_verbatim_with_traceable_source(self):
        source = cli.EXPERIMENT.parent / "_shared/src/prompts/baseline_v1.py"
        assignment = next(node for node in ast.parse(source.read_text()).body
                          if isinstance(node, ast.Assign)
                          and any(isinstance(target, ast.Name) and target.id == "STRICT_JUDGE_PROMPT"
                                  for target in node.targets))
        original = ast.literal_eval(assignment.value)
        self.assertEqual((cli.PROMPTS / "legacy-strict-v1.txt").read_text(), original)
        self.assertTrue((cli.PROMPTS / cli.STAGES["match"]).read_text().startswith(original))
        provenance = cli.read_json(cli.PROMPTS / "legacy-reuse-v1.json")
        self.assertEqual(cli.digest(source), provenance["source_file_sha256"])
        cli.verify_legacy_reuse(cli.PROMPTS)

    def test_real_pilot_bundle_uses_exact_frozen_sources_and_final_report_only(self):
        run = cli.EXPERIMENT / "runs/20261029T085326Z-detect-807382"
        bundle = cli.load_detector_bundle(run)
        self.assertEqual(len(bundle["report_blocks"]), 1)
        self.assertIn("--Vulnerability--", bundle["report_blocks"][0]["text"])
        self.assertNotIn("transfer", bundle["report_blocks"][0]["text"])
        self.assertEqual(bundle["references"][0]["id"], "V-1")
        self.assertEqual(hashlib.sha256(bundle["sources"][0]["text"].encode()).hexdigest(),
                         "25c9304953c675f648a617d26cbd8170a41cfeb35412b98f4c05bea5a24bf053")

    def test_preparation_detects_snapshot_tampering_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "prepared"
            run = cli.EXPERIMENT / "runs/20261029T085326Z-detect-807382"
            cli.prepare(run, output)
            self.assertEqual(cli.verify_prepared(output)["case_id"], cli.read_json(output / "bundle.json")["case_id"])
            with self.assertRaises(FileExistsError):
                cli.prepare(run, output)
            (output / "prompts/match-strict-v1.txt").write_text("tampered")
            with self.assertRaises(ValueError):
                cli.verify_prepared(output)

    def test_real_failed_detection_is_not_scored_as_a_normal_negative(self):
        run = cli.EXPERIMENT / "runs/20261029T085130Z-detect-bcf649"
        with self.assertRaises(ValueError):
            cli.load_detector_bundle(run)

    def test_changed_detector_source_or_report_is_rejected(self):
        original = cli.EXPERIMENT / "runs/20261029T085326Z-detect-807382"
        for changed in ("source", "report"):
            with self.subTest(changed=changed), tempfile.TemporaryDirectory() as directory:
                run = Path(directory) / "run"
                shutil.copytree(original, run)
                if changed == "source":
                    (run / "input/MainContractFlattened.sol").write_text("changed source")
                else:
                    result = cli.read_json(run / "output/result.json")
                    result["contracts"][0]["taint_report"] = "changed report"
                    cli.save(run / "output/result.json", result)
                with self.assertRaises(ValueError):
                    cli.load_detector_bundle(run)

    def test_cli_budget_is_checked_before_launching_another_task(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            prepared = root / "input"
            (prepared / "prompts").mkdir(parents=True)
            (prepared / "prompts/normalize-v1.txt").write_text("SYNTHETIC SYSTEM")
            output = root / "output"
            output.mkdir()
            settings = {"max_requests": 1, "max_input_chars": 1000}
            judge = cli.CodexJudge(prepared, output, settings)
            def fake_job(job, settings, runtime):
                cli.save(job.with_name("0001.codex-reply.json"), {"ok": True, "content": "{}"})
            with patch.object(cli.codex_transport, "run_job", side_effect=fake_job) as mocked:
                self.assertEqual(judge("normalize", {}), {})
                with self.assertRaises(ValueError):
                    judge("normalize", {})
                self.assertEqual(mocked.call_count, 1)

    def test_complete_artifact_pipeline_with_synthetic_cli_responses(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            prepared = cli.prepare(cli.EXPERIMENT / "runs/20261029T085326Z-detect-807382", root / "prepared")
            bundle = cli.verify_prepared(prepared)
            claim = bundle["report_blocks"][0]["text"]
            data = extraction()
            data["findings"][0]["evidence"][0]["quote"] = claim
            matches = match("not_matched")
            screening = screen()
            screening["source_evidence"][0].update(source_path="MainContractFlattened.sol", start_line=19, end_line=21)
            lenient = match()
            lenient["references"][0]["report_evidence"][0]["quote"] = claim
            responses = {"normalize": data, "match": matches, "match_lenient": lenient, "screen": screening}
            def fake_job(job, settings, runtime):
                request = cli.read_json(job)
                number = request["number"]
                prefix = job.parent / f"{number:04d}"
                stage = cli.read_json(prefix.with_suffix(".stage.json"))["stage"]
                cli.save(prefix.with_suffix(".codex-reply.json"), {
                    "ok": True, "content": json.dumps(responses[stage]),
                })
                cli.save(prefix.with_suffix(".cli-meta.json"), {
                    "status": "completed", "completed_turns": 1,
                    "usage": {"input_tokens": 10, "output_tokens": 5}, "synthetic": True,
                })
            settings = {"max_requests": 4, "max_input_chars": 100000,
                        "model": "synthetic", "reasoning_effort": "high", "request_timeout_seconds": 1}
            auth = subprocess.CompletedProcess(["codex", "login", "status"], 0, "Logged in using ChatGPT", "")
            with patch.object(cli.subprocess, "run", return_value=auth), \
                 patch.object(cli.subprocess, "check_output", return_value="synthetic CLI"), \
                 patch.object(cli.codex_transport, "run_job", side_effect=fake_job):
                output = cli.run_prepared(prepared, settings, root / "judge", synthetic=True)
            result = cli.read_json(output / "result.json")
            self.assertTrue(result["execution"]["synthetic"])
            self.assertEqual(result["summary"]["extra_pending_review"], 1)
            self.assertEqual(result["summary"]["known_fn"], 1)
            self.assertEqual(result["summary"]["fp"], 0)
            self.assertEqual(len(cli.read_json(output / "review-queue.json")["extra_pending_review"]), 1)
            self.assertEqual(cli.read_json(output / "execution.json")["cli_tasks_attempted"], 4)
            self.assertEqual(result["matching_metrics"]["strict"]["recall"], 0)
            self.assertEqual(result["matching_metrics"]["lenient"]["recall"], 1)
            self.assertEqual(cli.read_json(output / "matching-disagreements.json")["disagreements"][0]["kind"], "lenient_only")

    def test_malformed_model_json_is_preserved_as_incomplete(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "prompts").mkdir()
            (root / "prompts/normalize-v1.txt").write_text("SYNTHETIC SYSTEM")
            output = root / "output"
            output.mkdir()
            judge = cli.CodexJudge(root, output, {"max_requests": 2, "max_input_chars": 1000})
            def fake_job(job, settings, runtime):
                cli.save(job.with_name("0001.codex-reply.json"), {"ok": True, "content": "{truncated"})
            with patch.object(cli.codex_transport, "run_job", side_effect=fake_job):
                result = core.evaluate(BUNDLE, judge)
            self.assertEqual(judge.attempted, 1)
            self.assertEqual(result["summary"]["known_fn"], 0)
            self.assertIsNone(result["summary"]["known_recall"])
            self.assertEqual(cli.read_json(output / "calls/0001.codex-reply.json")["content"], "{truncated")

    def test_review_writes_a_new_version_and_preserves_parent_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = core.evaluate(BUNDLE, ask_with("not_matched"))
            parent = root / "result.json"
            cli.save(parent, original)
            before = cli.digest(parent)
            decisions = root / "decisions.json"
            cli.save(decisions, {"reviewer": "synthetic-human", "decisions": [
                {"finding_id": "F-1", "decision": "extra_tp", "reason": "Confirmed"}]})
            output = cli.review_result(parent, decisions, root / "review")
            self.assertEqual(cli.digest(parent), before)
            revised = cli.read_json(output / "result.json")
            self.assertEqual(revised["review_parent"]["sha256"], before)
            self.assertEqual(revised["summary"]["extra_tp"], 1)


if __name__ == "__main__":
    unittest.main()
