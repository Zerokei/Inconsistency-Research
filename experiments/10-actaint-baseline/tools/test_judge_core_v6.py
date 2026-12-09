"""Offline protocol and invariant tests for the v6 evaluation core."""

from copy import deepcopy
import unittest

from judge_core_v6 import (
    PROTOCOL_ID, apply_findings_review, apply_matching_reviews, apply_reviews, evaluate,
    resolve_disagreements, validate_alignment,
)


REPORT = "Function: withdraw; public caller can withdraw any user's funds without owner check."
SOURCES = [{"path": "Vault.sol", "text": "contract Vault {\n    function withdraw() public {}\n}\n"}]


def bundle(references=None):
    return {
        "case_id": "case-1", "detector_run_id": "run-1",
        "report_blocks": [{"id": "B-1", "text": REPORT}],
        "sources": deepcopy(SOURCES), "neutral_context": "Solidity 0.8.20",
        "references": references or [{"id": "V-1", "description": "Unauthorized withdraw allows theft."}],
        "calibration": {"version": "empty", "examples": []},
    }


def finding_data():
    return {"findings": [{"id": "F-1", "summary": "Anyone withdraws arbitrary funds.",
                          "root_cause": "Missing authorization check on withdraw.", "in_scope": True,
                          "evidence": [{"block_id": "B-1", "quote": "public caller can withdraw any user's funds without owner check"}]}],
            "blocks": [{"block_id": "B-1", "finding_ids": ["F-1"], "reason": "Final vulnerability claim."}]}


def match(reference, decision="matched", quote=None):
    return {"reference_id": reference["id"], "decision": decision,
            "reason": "The report describes the same missing authorization check.",
            "report_evidence": ([{"block_id": "B-1", "quote": quote or "public caller can withdraw any user's funds without owner check"}]
                                if decision == "matched" else [])}


def aligned(relation="known", refids=None):
    return {"findings": [{"finding_id": "F-1", "relation": relation,
                           "reference_ids": refids if refids is not None else (["V-1"] if relation == "known" else []),
                           "reason": "The finding maps to the same reported root cause."}]}


def supported_screen():
    return {"decision": "supported_serious", "reason": "Anyone can withdraw arbitrary funds.",
            "authorization_boundary": "Only the owner should withdraw.",
            "guard_analysis": "No owner guard is reported.", "attack_path": "Call withdraw directly.",
            "impact": "Unauthorized asset theft.", "preconditions": [],
            "source_evidence": [{"source_path": "Vault.sol", "start_line": 2, "end_line": 2,
                                 "quote": "    function withdraw() public {}"}]}


class V6CoreTests(unittest.TestCase):
    def test_findings_repair_retains_out_of_scope_claim_without_alignment_row(self):
        original = evaluate(bundle(), lambda stage, payload: (
            match(payload["reference"]) if stage in {"match", "match_lenient"}
            else finding_data() if stage == "normalize" else aligned()))
        replacement = finding_data()
        replacement["findings"][0]["in_scope"] = False
        revised = apply_findings_review(original, {"review_type": "human", "reviewer": "synthetic-human",
            "reason": "Synthetic scope repair", "extraction": replacement, "alignment": {"findings": []}})
        self.assertEqual(revised["findings"][0]["status"], "out_of_scope")
        self.assertEqual(revised["summary"]["known_tp"], 1)
        self.assertFalse(revised["summary"]["precision_is_final"])

    def test_mixed_attribution_cannot_be_bypassed_by_extra_human_review(self):
        original = evaluate(bundle(), lambda stage, payload: (
            match(payload["reference"]) if stage in {"match", "match_lenient"}
            else finding_data() if stage == "normalize" else aligned("mixed", ["V-1"])))
        with self.assertRaisesRegex(ValueError, "Resolve attribution"):
            apply_reviews(original, {"review_type": "human", "reviewer": "synthetic-human", "decisions": [
                {"finding_id": "F-1", "decision": "extra_tp", "reason": "Cannot count a mixed root as extra"}]})

    def test_unresolved_alignment_blocks_final_precision_even_with_extra_status(self):
        from judge_core_v6 import summarize
        original = evaluate(bundle(), lambda stage, payload: (
            match(payload["reference"]) if stage in {"match", "match_lenient"}
            else finding_data() if stage == "normalize" else aligned()))
        original["alignment"][0]["relation"] = "unresolved"
        original["findings"][0]["status"] = "extra_tp"
        summary = summarize(original)
        self.assertEqual(summary["extra_findings_status"], "incomplete_alignment")
        self.assertFalse(summary["precision_is_final"])

    def test_match_first_independent_and_extraction_failure_does_not_become_fn(self):
        calls = []

        def ask(stage, payload):
            calls.append((stage, deepcopy(payload)))
            if stage in {"match", "match_lenient"}:
                self.assertNotIn("findings", payload)
                self.assertEqual(set(payload["reference"]), {"id", "description"})
                return match(payload["reference"])
            if stage == "normalize":
                raise RuntimeError("simulated extraction failure")
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        self.assertEqual(PROTOCOL_ID, result["protocol_id"])
        self.assertEqual(["match", "match_lenient", "normalize"], [stage for stage, _ in calls])
        self.assertEqual("matched", result["references"][0]["decision"])
        self.assertEqual(1, result["summary"]["known_tp"])
        self.assertEqual(0, result["summary"]["known_fn"])
        self.assertEqual(1.0, result["summary"]["known_recall"])
        self.assertEqual("incomplete_extraction", result["summary"]["extra_findings_status"])
        self.assertIsNone(result["summary"]["precision"])

    def test_empty_report_is_deterministic_negative_without_any_model_calls(self):
        prepared = bundle()
        prepared["report_blocks"] = []

        def ask(stage, payload):
            raise AssertionError("Empty final report must not invoke a model")

        result = evaluate(prepared, ask)
        self.assertEqual("not_matched", result["references"][0]["decision"])
        self.assertEqual("not_matched", result["lenient_references"][0]["decision"])
        self.assertEqual(1, result["summary"]["known_fn"])
        self.assertEqual("complete", result["summary"]["known_recall_status"])
        self.assertEqual(0.0, result["summary"]["known_recall"])
        self.assertIsNone(result["summary"]["precision"])
        self.assertFalse(result["summary"]["precision_is_final"])
        self.assertEqual("undefined_no_findings", result["summary"]["precision_status"])
        self.assertEqual("completed", result["summary"]["status"])

    def test_result_retains_matching_context_for_example_export(self):
        result = evaluate(bundle(), lambda stage, payload: (
            match(payload["reference"]) if stage in {"match", "match_lenient"}
            else finding_data() if stage == "normalize"
            else aligned() if stage == "align"
            else (_ for _ in ()).throw(AssertionError(stage))))
        self.assertEqual(bundle()["report_blocks"], result["matching_context"]["report_blocks"])
        self.assertEqual(bundle()["references"], result["matching_context"]["references"])
        self.assertEqual(bundle()["sources"], result["matching_context"]["sources"])

    def test_lenient_failure_does_not_block_completed_strict_recall(self):
        def ask(stage, payload):
            if stage == "match":
                return match(payload["reference"])
            if stage == "match_lenient":
                raise RuntimeError("lenient transport failure")
            if stage == "normalize":
                return finding_data()
            if stage == "align":
                return aligned()
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        self.assertEqual(1.0, result["summary"]["known_recall"])
        self.assertEqual("complete", result["summary"]["known_recall_status"])
        self.assertEqual("incomplete", result["summary"]["lenient_matching_status"])
        self.assertTrue(result["summary"]["strict_matching_final"])

    def test_reference_quality_context_is_passed_only_to_match_stage(self):
        prepared = bundle()
        prepared["references"][0]["structured_context"] = {"boundary": "owner only"}
        prepared["references"][0]["reference_quality"] = "human_verified"
        prepared["identity"] = {"project_id": "p1", "split": "calibration", "source_sha256": "a" * 64}
        seen = []

        def ask(stage, payload):
            seen.append((stage, deepcopy(payload)))
            if stage in {"match", "match_lenient"}:
                self.assertIn("structured_context", payload["reference"])
                self.assertIn("reference_quality", payload["reference"])
                return match(payload["reference"])
            if stage == "normalize":
                self.assertNotIn("references", payload)
                return finding_data()
            if stage == "align":
                self.assertNotIn("description", str(payload))
                return aligned()
            raise AssertionError(stage)

        result = evaluate(prepared, ask)
        self.assertEqual(prepared["identity"], result["identity"])
        self.assertFalse(any(stage == "screen" for stage, _ in seen))

    def test_alignment_only_receives_strict_hits_without_reference_descriptions(self):
        stages = []

        def ask(stage, payload):
            stages.append(stage)
            if stage in {"match", "match_lenient"}:
                return match(payload["reference"])
            if stage == "normalize":
                return finding_data()
            if stage == "align":
                self.assertEqual([{"reference_id": "V-1", "report_evidence": match({"id": "V-1"})["report_evidence"]}],
                                 payload["known_matches"])
                self.assertNotIn("references", payload)
                self.assertNotIn("description", str(payload))
                return aligned()
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        self.assertEqual(["match", "match_lenient", "normalize", "align"], stages)
        self.assertEqual("known_tp", result["findings"][0]["status"])
        self.assertEqual([], result["extraction_coverage_gaps"])

    def test_extra_finding_screen_does_not_receive_ground_truth(self):
        calls = []

        def ask(stage, payload):
            calls.append((stage, deepcopy(payload)))
            if stage in {"match", "match_lenient"}:
                return match(payload["reference"], "not_matched")
            if stage == "normalize":
                return finding_data()
            if stage == "align":
                self.assertEqual([], payload["known_matches"])
                return aligned("unmatched")
            if stage == "screen":
                self.assertNotIn("references", payload)
                self.assertNotIn("description", str(payload))
                return {"decision": "supported_serious", "reason": "Anyone can withdraw arbitrary funds.",
                        "authorization_boundary": "Only the owner should withdraw.",
                        "guard_analysis": "No owner guard is reported.", "attack_path": "Call withdraw directly.",
                        "impact": "Unauthorized asset theft.", "preconditions": [],
                        "source_evidence": [{"source_path": "Vault.sol", "start_line": 2, "end_line": 2,
                                             "quote": "    function withdraw() public {}"}]}
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        self.assertEqual("extra_pending_review", result["findings"][0]["status"])
        self.assertEqual("awaiting_human_review", result["summary"]["extra_findings_status"])
        self.assertIsNone(result["summary"]["precision"])
        self.assertNotIn("references", dict(calls[-1][1]))

    def test_strict_hit_without_normalized_mapping_is_coverage_gap_not_lost_tp(self):
        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                return match(payload["reference"])
            if stage == "normalize":
                return {"findings": [], "blocks": [{"block_id": "B-1", "finding_ids": [], "reason": "No finding."}]}
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        self.assertEqual(1, result["summary"]["known_tp"])
        self.assertEqual(0, result["summary"]["known_fn"])
        self.assertEqual(1, result["summary"]["extraction_coverage_gap_count"])
        self.assertEqual("incomplete_coverage_gaps", result["summary"]["extra_findings_status"])
        self.assertTrue(result["summary"]["known_recall"] == 1.0)
        self.assertTrue(result["summary"]["strict_matching_final"])
        self.assertIsNone(result["summary"]["precision"])

    def test_incomplete_strict_matching_blocks_extra_classification_and_screening(self):
        calls = []

        def ask(stage, payload):
            calls.append(stage)
            if stage == "match":
                raise RuntimeError("strict matching failed")
            if stage == "match_lenient":
                return match(payload["reference"], "not_matched")
            if stage == "normalize":
                return finding_data()
            if stage == "align":
                return aligned("unmatched")
            if stage == "screen":
                raise AssertionError("No candidate screen before strict matching is complete")
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        self.assertNotIn("screen", calls)
        self.assertEqual("alignment_unresolved", result["findings"][0]["status"])
        self.assertEqual("incomplete_known_matching", result["summary"]["extra_findings_status"])
        self.assertIsNone(result["summary"]["precision"])

    def test_mixed_alignment_is_not_screened_or_counted_as_extra(self):
        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                return match(payload["reference"])
            if stage == "normalize":
                return finding_data()
            if stage == "align":
                return aligned("mixed", ["V-1"])
            raise AssertionError(f"Unexpected stage {stage}")

        result = evaluate(bundle(), ask)
        self.assertEqual("alignment_unresolved", result["findings"][0]["status"])
        self.assertEqual(0, result["summary"]["extra_tp"])
        self.assertEqual(0, result["summary"]["fp"])
        self.assertEqual("incomplete_alignment", result["summary"]["extra_findings_status"])
        self.assertTrue(result["summary"]["strict_matching_final"])

    def test_same_exact_evidence_cannot_score_two_gt(self):
        refs = [{"id": "V-1", "description": "First root."}, {"id": "V-2", "description": "Second root."}]

        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                return match(payload["reference"])
            if stage == "normalize":
                return finding_data()
            if stage == "align":
                return aligned()
            raise AssertionError(stage)

        result = evaluate(bundle(refs), ask)
        self.assertEqual(2, result["summary"]["known_tp"])
        self.assertEqual(1, result["summary"]["counting_conflict_count"])
        self.assertEqual("incomplete_or_counting_conflict", result["summary"]["strict_matching_status"])
        self.assertIsNone(result["summary"]["known_recall"])
        self.assertEqual(1.0, result["summary"]["known_recall_effective_candidate"])
        self.assertEqual(1.0, result["matching_metrics"]["strict_raw"]["recall"])

    def test_two_independent_nonoverlapping_claims_in_one_block_can_both_match(self):
        block_text = "Claim A: owner check missing. Claim B: role check missing."
        refs = [{"id": "V-1", "description": "Claim A root."}, {"id": "V-2", "description": "Claim B root."}]
        findings = {"findings": [
            {"id": "F-1", "summary": "Claim A", "root_cause": "Owner check absent.", "in_scope": True,
             "evidence": [{"block_id": "B-1", "quote": "Claim A: owner check missing."}]},
            {"id": "F-2", "summary": "Claim B", "root_cause": "Role check absent.", "in_scope": True,
             "evidence": [{"block_id": "B-1", "quote": "Claim B: role check missing."}]},
        ], "blocks": [{"block_id": "B-1", "finding_ids": ["F-1", "F-2"], "reason": "Two independent claims."}]}

        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                quote = "Claim A: owner check missing." if payload["reference"]["id"] == "V-1" else "Claim B: role check missing."
                return match(payload["reference"], quote=quote)
            if stage == "normalize":
                return findings
            if stage == "align":
                return {"findings": [
                    {"finding_id": "F-1", "relation": "known", "reference_ids": ["V-1"], "reason": "A maps to V-1."},
                    {"finding_id": "F-2", "relation": "known", "reference_ids": ["V-2"], "reason": "B maps to V-2."},
                ]}
            raise AssertionError(stage)

        prepared = bundle(refs)
        prepared["report_blocks"] = [{"id": "B-1", "text": block_text}]
        result = evaluate(prepared, ask)
        self.assertEqual(0, result["summary"]["counting_conflict_count"])
        self.assertEqual(2, result["summary"]["known_tp"])
        self.assertEqual(1.0, result["summary"]["known_recall"])
        self.assertTrue(result["summary"]["strict_matching_final"])

    def test_repeated_report_of_one_gt_root_cause_remains_one_tp_and_final(self):
        quote = "Unauthorized payout if owner check absent."
        report = f"{quote} {quote}"
        prepared = bundle()
        prepared["report_blocks"] = [{"id": "B-1", "text": report}]
        extracted = {"findings": [{"id": "F-1", "summary": "Owner check missing permits payout.",
                                    "root_cause": "Authorization check missing on payout.", "in_scope": True,
                                    "evidence": [{"block_id": "B-1", "quote": quote}]}],
                     "blocks": [{"block_id": "B-1", "finding_ids": ["F-1"], "reason": "Repeated same root claim."}]}

        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                return match(payload["reference"], quote=quote)
            if stage == "normalize":
                return extracted
            if stage == "align":
                return aligned()
            raise AssertionError(stage)

        result = evaluate(prepared, ask)
        self.assertEqual(0, result["summary"]["counting_conflict_count"])
        self.assertEqual(1, result["summary"]["known_tp"])
        self.assertEqual(1.0, result["summary"]["known_recall"])
        self.assertTrue(result["summary"]["strict_matching_final"])

    def test_overlapping_different_quotes_for_independent_gt_are_counting_conflict(self):
        block_text = "Potential issue: owner check missing along path."
        refs = [{"id": "V-1", "description": "Owner authorization absent."},
                {"id": "V-2", "description": "Unprotected path."}]

        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                quote = "owner check missing" if payload["reference"]["id"] == "V-1" else "check missing along path"
                return match(payload["reference"], quote=quote)
            if stage == "normalize":
                data = finding_data()
                data["findings"][0]["evidence"][0]["quote"] = block_text
                return data
            if stage == "align":
                return aligned()
            if stage == "screen":
                raise AssertionError("Counting conflict must block extra screening")
            raise AssertionError(stage)

        prepared = bundle(refs)
        prepared["report_blocks"] = [{"id": "B-1", "text": block_text}]
        result = evaluate(prepared, ask)
        self.assertEqual(2, result["summary"]["known_tp"])
        self.assertIsNone(result["summary"]["known_recall"])
        self.assertFalse(result["summary"]["strict_matching_final"])
        self.assertIn("overlapping_claims", {row["type"] for row in result["counting_conflicts"]})

    def test_human_precise_nonoverlapping_citations_clear_cross_gt_conflict(self):
        block_text = "Claim A: owner check missing. Claim B: role check missing."
        refs = [{"id": "V-1", "description": "Claim A."}, {"id": "V-2", "description": "Claim B."}]
        prepared = bundle(refs)
        prepared["report_blocks"] = [{"id": "B-1", "text": block_text}]

        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                return match(payload["reference"], quote="check missing")
            if stage == "normalize":
                data = finding_data()
                data["findings"][0]["evidence"][0]["quote"] = block_text
                return data
            if stage == "align":
                return aligned("unresolved", ["V-1"])
            raise AssertionError(stage)

        result = evaluate(prepared, ask)
        self.assertGreater(result["summary"]["counting_conflict_count"], 0)
        self.assertIn("ambiguous_location", {row["type"] for row in result["counting_conflicts"]})
        decisions = []
        for rid, quote in (("V-1", "Claim A: owner check missing."),
                           ("V-2", "Claim B: role check missing.")):
            decisions.append({"reference_id": rid, "rubric": "strict", "decision": "matched",
                              "reason": "More precise report citation identifies a distinct claim.",
                              "report_evidence": [{"block_id": "B-1", "quote": quote}],
                              "source_evidence": [{"source_path": "Vault.sol", "start_line": 2, "end_line": 2,
                                                   "quote": "    function withdraw() public {}"}],
                              "category": "equivalent_analysis"})
        result = apply_matching_reviews(result, {"review_type": "human", "reviewer": "human", "decisions": decisions})
        self.assertEqual(0, result["summary"]["counting_conflict_count"])
        self.assertEqual(1.0, result["summary"]["known_recall"])

    def test_one_side_match_review_does_not_close_disagreement(self):
        def ask(stage, payload):
            if stage == "match":
                return match(payload["reference"], "matched")
            if stage == "match_lenient":
                return match(payload["reference"], "not_matched")
            if stage == "normalize":
                return finding_data()
            if stage == "align":
                return aligned()
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        decision = {"reference_id": "V-1", "rubric": "lenient", "decision": "matched",
                    "reason": "A human confirmed the broad functional coverage.",
                    "report_evidence": match({"id": "V-1"})["report_evidence"],
                    "source_evidence": [{"source_path": "Vault.sol", "start_line": 2, "end_line": 2,
                                         "quote": "    function withdraw() public {}"}],
                    "category": "rubric_difference"}
        result = apply_matching_reviews(result, {"review_type": "human", "reviewer": "human", "decisions": [decision]})
        self.assertNotEqual("reviewed", result["disagreements"][0]["review_status"])
        current = result["disagreements"][0]["digest"]
        result = resolve_disagreements(result, {"review_type": "human", "reviewer": "human", "decisions": [
            {"reference_id": "V-1", "digest": current, "reason": "The scale difference is intentional.",
             "category": "rubric_difference"}
        ]})
        self.assertEqual("reviewed", result["disagreements"][0]["review_status"])

    def test_both_matched_with_different_evidence_is_a_reviewable_disagreement(self):
        def ask(stage, payload):
            if stage == "match":
                return match(payload["reference"], quote="caller")
            if stage == "match_lenient":
                return match(payload["reference"], quote="without owner check")
            if stage == "normalize":
                data = finding_data()
                data["findings"][0]["evidence"][0]["quote"] = REPORT
                return data
            if stage == "align":
                return aligned()
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        self.assertEqual("evidence_set_difference", result["disagreements"][0]["kind"])
        self.assertEqual("pending", result["disagreements"][0]["review_status"])

    def test_stale_disagreement_digest_cannot_close(self):
        def ask(stage, payload):
            if stage == "match":
                return match(payload["reference"], "matched")
            if stage == "match_lenient":
                return match(payload["reference"], "not_matched")
            if stage == "normalize":
                return finding_data()
            if stage == "align":
                return aligned()
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        with self.assertRaises(ValueError):
            resolve_disagreements(result, {"review_type": "human", "reviewer": "human", "decisions": [
                {"reference_id": "V-1", "digest": "0" * 64, "reason": "Stale.", "category": "other"}
            ]})

    def test_findings_review_can_repair_extraction_gap_without_reusing_stale_screen(self):
        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                return match(payload["reference"])
            if stage == "normalize":
                return {"findings": [], "blocks": [{"block_id": "B-1", "finding_ids": [], "reason": "Missed."}]}
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        review = {"review_type": "human", "reviewer": "human", "reason": "Recovered the explicit claim from the report.",
                  "extraction": finding_data(), "alignment": aligned()}
        result = apply_findings_review(result, review)
        self.assertEqual(1, result["summary"]["known_tp"])
        self.assertEqual([], result["extraction_coverage_gaps"])
        self.assertEqual("known_tp", result["findings"][0]["status"])

    def test_human_matching_review_has_no_finding_ids(self):
        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                return match(payload["reference"], "not_matched")
            if stage == "normalize":
                return {"findings": [], "blocks": [{"block_id": "B-1", "finding_ids": [], "reason": "No final claim."}]}
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        row = {"reference_id": "V-1", "rubric": "strict", "decision": "matched",
               "reason": "Human confirms the report contains the defect.",
               "report_evidence": match({"id": "V-1"})["report_evidence"],
               "source_evidence": [{"source_path": "Vault.sol", "start_line": 2, "end_line": 2,
                                    "quote": "    function withdraw() public {}"}],
               "category": "equivalent_analysis"}
        reviewed = apply_matching_reviews(result, {"review_type": "human", "reviewer": "human", "decisions": [row]})
        self.assertEqual("matched", reviewed["references"][0]["decision"])
        self.assertNotIn("finding_ids", reviewed["references"][0])
        self.assertEqual(1, reviewed["summary"]["known_tp"])

    def test_human_matching_change_invalidates_stale_known_alignment(self):
        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                return match(payload["reference"])
            if stage == "normalize":
                return finding_data()
            if stage == "align":
                return aligned()
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        row = {"reference_id": "V-1", "rubric": "strict", "decision": "not_matched",
               "reason": "Human judged the reference not covered.", "report_evidence": [],
               "source_evidence": [{"source_path": "Vault.sol", "start_line": 2, "end_line": 2,
                                    "quote": "    function withdraw() public {}"}],
               "category": "judge_misjudgment"}
        result = apply_matching_reviews(result, {"review_type": "human", "reviewer": "human", "decisions": [row]})
        self.assertEqual("alignment_unresolved", result["findings"][0]["status"])
        self.assertEqual("incomplete_alignment", result["summary"]["extra_findings_status"])
        self.assertEqual("not_matched", result["references"][0]["decision"])

    def test_extra_unresolved_decision_prevents_final_precision(self):
        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                return match(payload["reference"], "not_matched")
            if stage == "normalize":
                return finding_data()
            if stage == "align":
                return aligned("unmatched")
            if stage == "screen":
                return {"decision": "supported_serious", "reason": "Possible serious issue.",
                        "authorization_boundary": "Owner only.", "guard_analysis": "No guard stated.",
                        "attack_path": "Call withdraw.", "impact": "Asset theft.", "preconditions": [],
                        "source_evidence": [{"source_path": "Vault.sol", "start_line": 2, "end_line": 2,
                                             "quote": "    function withdraw() public {}"}]}
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        result = apply_reviews(result, {"review_type": "human", "reviewer": "human", "decisions": [
            {"finding_id": "F-1", "decision": "unresolved", "reason": "Need more protocol context."}
        ]})
        self.assertEqual("awaiting_human_review", result["summary"]["extra_findings_status"])
        self.assertFalse(result["summary"]["precision_is_final"])

    def test_resolved_screen_failure_is_not_a_permanent_precision_veto(self):
        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                return match(payload["reference"], "not_matched")
            if stage == "normalize":
                return finding_data()
            if stage == "align":
                return aligned("unmatched")
            if stage == "screen":
                raise RuntimeError("transient screen transport error")
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        result = apply_reviews(result, {"review_type": "human", "reviewer": "human", "decisions": [
            {"finding_id": "F-1", "decision": "fp", "reason": "Human source review resolved the candidate."}
        ]})
        self.assertEqual(1, result["summary"]["evaluation_error_count"])
        self.assertEqual("complete", result["summary"]["precision_status"])
        self.assertTrue(result["summary"]["precision_is_final"])

    def test_human_extra_review_survives_realigning_same_root(self):
        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                return match(payload["reference"], "not_matched")
            if stage == "normalize":
                return finding_data()
            if stage == "align":
                return aligned("unmatched")
            if stage == "screen":
                return supported_screen()
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        result = apply_reviews(result, {"review_type": "human", "reviewer": "human", "decisions": [
            {"finding_id": "F-1", "decision": "extra_tp", "reason": "Human confirmed the extra vulnerability."}
        ]})
        review = {"review_type": "human", "reviewer": "human", "reason": "Rechecked same claim mapping.",
                  "extraction": finding_data(), "alignment": aligned("unmatched")}
        result = apply_findings_review(result, review)
        self.assertEqual("extra_tp", result["findings"][0]["status"])
        self.assertEqual(1, len(result["extra_review_history"]))

    def test_resolved_not_matched_requires_nonempty_source_citation(self):
        def ask(stage, payload):
            if stage in {"match", "match_lenient"}:
                return match(payload["reference"], "not_matched")
            if stage == "normalize":
                return {"findings": [], "blocks": [{"block_id": "B-1", "finding_ids": [], "reason": "No claim."}]}
            raise AssertionError(stage)

        result = evaluate(bundle(), ask)
        decision = {"reference_id": "V-1", "rubric": "strict", "decision": "not_matched",
                    "reason": "No relevant report claim.", "report_evidence": [], "source_evidence": [],
                    "category": "judge_misjudgment"}
        with self.assertRaises(ValueError):
            apply_matching_reviews(result, {"review_type": "human", "reviewer": "human", "decisions": [decision]})

    def test_atomic_known_finding_cannot_map_to_multiple_references(self):
        block = {"id": "B-1", "text": "permission denied; caller cannot withdraw"}
        finding = {"id": "F-1", "summary": "claim", "root_cause": "cause", "in_scope": True,
                   "evidence": [{"block_id": "B-1", "quote": block["text"]}]}
        strict = [{"reference_id": "V-1", "decision": "matched", "reason": "same",
                   "report_evidence": [{"block_id": "B-1", "quote": "permission denied"}]},
                  {"reference_id": "V-2", "decision": "matched", "reason": "same",
                   "report_evidence": [{"block_id": "B-1", "quote": "caller cannot withdraw"}]}]
        with self.assertRaises(ValueError):
            validate_alignment({"findings": [{"finding_id": "F-1", "relation": "known",
                                               "reference_ids": ["V-1", "V-2"], "reason": "two roots"}]},
                               [finding], strict, [block])


if __name__ == "__main__":
    unittest.main()
