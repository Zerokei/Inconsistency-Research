"""Offline readiness, isolation, and review-gate tests for Judge v7."""

from copy import deepcopy
import unittest

import judge_core_v6 as v6
from judge_core_v7 import (
    PROTOCOL_ID, apply_findings_review, apply_matching_reviews, apply_reviews,
    evaluate, resolve_disagreements,
)


def bundle(admitted=("V-1",), *, report=True):
    registry = [
        {"id": "V-1", "admitted": "V-1" in admitted, "review_status": "source_checked",
         "withheld_reasons": [] if "V-1" in admitted else ["disputed"]},
        {"id": "V-2", "admitted": "V-2" in admitted,
         "review_status": "source_checked" if "V-2" in admitted else "insufficient_evidence",
         "withheld_reasons": [] if "V-2" in admitted else ["missing evidence"]},
    ]
    refs = [
        {"id": ref_id, "description": f"Unauthorized withdrawal {ref_id}.",
         "structured_context": {"deployment": {}, "locations": [], "evidence": [],
                               "qualifications": [{"kind": "inference",
                                                   "statement": "missing owner check",
                                                   "affects": "root_cause"}],
                               "review": {"reviewer": "secret"}},
         "review": {"status": "should never reach model"}, "source_sha256": "secret"}
        for ref_id in admitted
    ]
    return {
        "case_id": "case-1", "detector_run_id": "run-1", "references": refs,
        "reference_registry": registry,
        "gt_readiness": {"status": "ready" if len(admitted) == 2 else
                         "not_ready" if not admitted else "partial",
                         "total": 2, "accepted": len(admitted),
                         "withheld": 2 - len(admitted),
                         "accepted_review_statuses": sorted({"source_checked" for _ in admitted}
                                                             or {"human_reviewed", "source_checked"})},
        "report_blocks": ([{"id": "B-1", "text": "Anyone can withdraw from any account."}]
                          if report else []),
        "sources": [{"path": "Vault.sol", "text": "contract Vault {}\n"}],
        "neutral_context": "Solidity 0.8.20",
        "calibration": {"version": "empty", "examples": []},
    }


def match(reference, decision="matched"):
    return {"reference_id": reference["id"], "decision": decision,
            "reason": "The report identifies the same authorization defect.",
            "report_evidence": ([{"block_id": "B-1", "quote": "Anyone can withdraw from any account."}]
                                if decision == "matched" else [])}


class V7ReadinessTests(unittest.TestCase):
    def test_fully_ready_empty_report_matches_v6_metrics(self):
        prepared = bundle(admitted=("V-1", "V-2"), report=False)
        old = v6.evaluate({key: value for key, value in prepared.items()
                           if key not in {"reference_registry", "gt_readiness"}},
                          lambda *_: self.fail("Empty report must not call model"))
        new = evaluate(prepared, lambda *_: self.fail("Empty report must not call model"))
        self.assertEqual(PROTOCOL_ID, new["protocol_id"])
        self.assertEqual(old["matching_metrics"], new["matching_metrics"])
        self.assertEqual(old["summary"]["known_recall"], new["summary"]["known_recall"])
        self.assertEqual("ready", new["gt_readiness_status"])

    def test_fully_ready_model_payloads_exclude_registry_and_review_metadata(self):
        prepared = bundle(admitted=("V-1", "V-2"))
        calls = []

        def ask(stage, payload):
            calls.append(stage)
            self.assertNotIn("reference_registry", payload)
            self.assertNotIn("gt_readiness", payload)
            if stage in {"match", "match_lenient"}:
                self.assertEqual({"id", "description", "structured_context"},
                                 set(payload["reference"]))
                self.assertNotIn("review", payload["reference"])
                self.assertNotIn("source_sha256", payload["reference"])
                self.assertNotIn("review", payload["reference"]["structured_context"])
                return match(payload["reference"])
            self.assertNotIn("reference_context", payload)
            if stage == "normalize":
                raise RuntimeError("stop after prompt isolation check")
            self.fail(f"Unexpected stage after normalize failure: {stage}")

        result = evaluate(prepared, ask)
        self.assertEqual(["match", "match_lenient", "match", "match_lenient", "normalize"], calls)
        self.assertEqual("ready", result["summary"]["gt_readiness_status"])

    def test_calibration_projection_keeps_teaching_fields_and_drops_provenance(self):
        prepared = bundle()
        prepared["calibration"]["examples"] = [{
            "id": "EX-1", "rubric": "strict", "report_text": "A public withdrawal lacks a guard.",
            "reference_text": "Withdrawal is restricted to the owner.", "decision": "matched",
            "explanation": "Both describe the same missing owner authorization.",
            "source_evidence": [{"source_path": "Vault.sol", "start_line": 4, "end_line": 4,
                                 "quote": "function withdraw() public {}", "sha256": "secret-source-hash"}],
            "reviewer": "secret-reviewer", "review_result_sha256": "secret-review-hash",
            "origin": {"project": "secret-project", "source_sha256": "secret-origin-hash"},
        }, {"id": "EX-2", "rubric": "lenient", "report_text": "A public withdrawal lacks a guard.",
            "reference_text": "Withdrawal is restricted to the owner.", "decision": "matched",
            "explanation": "Function and authorization family agree.", "source_evidence": []}]
        seen = []

        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                seen.extend(payload["calibration_examples"])
                example = payload["calibration_examples"][0]
                self.assertEqual({"id", "rubric", "report_text", "reference_text", "decision",
                                  "explanation", "source_evidence"}, set(example))
                self.assertEqual("matched", example["decision"])
                self.assertIn("same missing owner authorization", example["explanation"])
                if example["id"] == "EX-1":
                    self.assertEqual({"source_path", "start_line", "end_line", "quote"},
                                     set(example["source_evidence"][0]))
                    serialized = str(example)
                    for forbidden in ("secret-reviewer", "secret-review-hash", "secret-project",
                                      "secret-source-hash", "origin"):
                        self.assertNotIn(forbidden, serialized)
                return match(payload["reference"])
            self.fail(f"Unexpected stage: {stage}")

        result = evaluate(prepared, ask)
        self.assertEqual(2, len(seen))
        self.assertEqual("gt_not_ready", result["summary"]["status"])

    def test_every_stage_receives_its_explicit_context_projection(self):
        prepared = bundle(admitted=("V-1", "V-2"))
        calls = []

        def ask(stage, payload):
            calls.append(stage)
            self.assertNotIn("gt_readiness", payload)
            self.assertNotIn("reference_registry", payload)
            if stage in {"match", "match_lenient"}:
                self.assertEqual({"report_blocks", "reference", "calibration_examples"}, set(payload))
                return match(payload["reference"], "not_matched")
            if stage == "normalize":
                self.assertEqual({"report_blocks"}, set(payload))
                return {"findings": [{"id": "F-1", "summary": "Unrestricted withdrawal.",
                                      "root_cause": "No authorization guard.", "in_scope": True,
                                      "evidence": [{"block_id": "B-1",
                                                    "quote": "Anyone can withdraw from any account."}]}],
                        "blocks": [{"block_id": "B-1", "finding_ids": ["F-1"],
                                    "reason": "Final detector claim."}]}
            if stage == "align":
                self.assertEqual({"report_blocks", "findings", "known_matches"}, set(payload))
                self.assertEqual([], payload["known_matches"])
                return {"findings": [{"finding_id": "F-1", "relation": "unmatched",
                                      "reference_ids": [], "reason": "Different root cause."}]}
            if stage == "screen":
                self.assertEqual({"finding", "sources", "neutral_context"}, set(payload))
                self.assertEqual({"id", "summary", "root_cause", "in_scope", "evidence"},
                                 set(payload["finding"]))
                self.assertEqual({"path", "numbered_source"}, set(payload["sources"][0]))
                return {"decision": "supported_serious", "reason": "Unauthorized asset withdrawal.",
                        "authorization_boundary": "Only the owner should withdraw.",
                        "guard_analysis": "No access control is applied.",
                        "attack_path": "Call withdraw directly.", "impact": "Asset theft.",
                        "preconditions": [],
                        "source_evidence": [{"source_path": "Vault.sol", "start_line": 1,
                                             "end_line": 1, "quote": "contract Vault {}"}]}
            self.fail(f"Unexpected stage: {stage}")

        result = evaluate(prepared, ask)
        self.assertEqual(["match", "match_lenient", "match", "match_lenient",
                          "normalize", "align", "screen"], calls)
        self.assertEqual("extra_pending_review", result["findings"][0]["status"])

    def test_partial_only_matches_admitted_references_and_never_runs_extra_stages(self):
        calls = []

        def ask(stage, payload):
            calls.append((stage, deepcopy(payload)))
            self.assertNotIn("reference_registry", payload)
            self.assertNotIn("gt_readiness", payload)
            self.assertEqual({"id", "description", "structured_context"},
                             set(payload["reference"]))
            self.assertNotIn("review", payload["reference"])
            self.assertNotIn("source_sha256", payload["reference"])
            return match(payload["reference"], "not_matched")

        result = evaluate(bundle(), ask)
        self.assertEqual(["match", "match_lenient"], [stage for stage, _ in calls])
        self.assertEqual(["V-1"], [row["reference_id"] for row in result["references"]])
        self.assertEqual("gt_not_ready", result["summary"]["status"])
        self.assertIsNone(result["summary"]["known_recall"])
        self.assertIsNone(result["summary"]["known_fn"])
        self.assertEqual(1, result["summary"]["known_tp"] * 0 + result["summary"]["accepted_reference_count"])
        self.assertEqual(1, result["summary"]["ready_subset_metrics"]["strict"]["missed"])
        self.assertEqual("withheld_by_gt_readiness", result["summary"]["extra_findings_status"])

    def test_empty_report_counts_only_ready_subset_misses_and_no_model_calls(self):
        result = evaluate(bundle(report=False), lambda *_: self.fail("Empty report must be deterministic"))
        self.assertEqual(1, result["summary"]["ready_subset_metrics"]["strict"]["missed"])
        self.assertIsNone(result["summary"]["known_fn"])
        self.assertIsNone(result["summary"]["known_recall"])
        self.assertEqual(0, result["summary"]["fp"])
        self.assertEqual(0, result["summary"]["extra_tp"])

    def test_all_withheld_makes_zero_model_calls_and_no_false_fn_or_fp(self):
        result = evaluate(bundle(admitted=()), lambda *_: self.fail("All-withheld case must make no calls"))
        self.assertEqual([], result["references"])
        self.assertEqual("not_ready", result["gt_readiness"]["status"])
        self.assertIsNone(result["summary"]["known_fn"])
        self.assertIsNone(result["summary"]["known_recall"])
        self.assertEqual(0, result["summary"]["fp"])
        self.assertEqual(0, result["summary"]["extra_tp"])

    def test_subset_match_error_is_separate_and_case_recall_stays_unknown(self):
        def ask(stage, payload):
            if stage == "match":
                return match(payload["reference"])
            if stage == "match_lenient":
                raise RuntimeError("synthetic transport error")
            self.fail(f"Unexpected stage: {stage}")

        result = evaluate(bundle(), ask)
        self.assertEqual("matched", result["references"][0]["decision"])
        self.assertEqual("evaluation_incomplete", result["lenient_references"][0]["decision"])
        self.assertEqual(1, result["summary"]["ready_subset_metrics"]["strict"]["detected"])
        self.assertEqual(1, result["summary"]["ready_subset_metrics"]["lenient"]["unresolved"])
        self.assertIsNone(result["summary"]["known_recall"])
        self.assertEqual(1, result["summary"]["evaluation_error_count"])

    def test_partial_human_match_review_preserves_gt_gate_and_extra_review_is_blocked(self):
        result = evaluate(bundle(), lambda stage, payload: match(payload["reference"]))
        reviewed = apply_matching_reviews(result, {
            "review_type": "human", "reviewer": "synthetic-human", "decisions": [{
                "reference_id": "V-1", "rubric": "strict", "decision": "unresolved",
                "reason": "Need more evidence", "report_evidence": [], "source_evidence": [],
                "category": "other",
            }],
        })
        self.assertEqual(PROTOCOL_ID, reviewed["protocol_id"])
        self.assertIsNone(reviewed["summary"]["known_recall"])
        self.assertIsNone(reviewed["summary"]["precision"])
        self.assertEqual("withheld_by_gt_readiness", reviewed["summary"]["extra_findings_status"])
        with self.assertRaisesRegex(ValueError, "GT reference is withheld"):
            apply_reviews(reviewed, {})
        with self.assertRaisesRegex(ValueError, "GT reference is withheld"):
            apply_findings_review(reviewed, {})

    def test_readiness_counters_cannot_be_forged(self):
        prepared = bundle()
        prepared["gt_readiness"]["withheld"] = 0
        with self.assertRaisesRegex(ValueError, "withheld disagrees"):
            evaluate(prepared, lambda *_: self.fail("Malformed readiness must fail before calls"))

    def test_admitted_disputed_reference_cannot_self_authorize_with_custom_allowlist(self):
        prepared = bundle()
        prepared["reference_registry"][0]["review_status"] = "disputed"
        prepared["gt_readiness"]["accepted_review_statuses"] = ["disputed"]
        with self.assertRaisesRegex(ValueError, "allowed v7 review statuses"):
            evaluate(prepared, lambda *_: self.fail("Disallowed status must fail before calls"))


if __name__ == "__main__":
    unittest.main()

