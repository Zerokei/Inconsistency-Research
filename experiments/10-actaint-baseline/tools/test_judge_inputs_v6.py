from __future__ import annotations

import copy
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import judge_inputs_v6 as v6


def source_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sample_bundle() -> dict:
    source = "contract C {\n  // owner guard\n  address owner;\n  function set() public { owner = msg.sender; }\n}\n"
    report = "A public set function lets any caller replace owner."
    return {
        "case_id": "case-target",
        "report_blocks": [{"id": "B-1", "text": report}],
        "sources": [{"path": "C.sol", "sha256": source_hash(source), "text": source}],
        "references": [{"id": "V-1", "description": "Frozen GT description"}],
    }


def identity(bundle: dict | None = None, case_id: str = "case-cal", project_id: str = "project-cal") -> dict:
    bundle = bundle or {
        "case_id": case_id,
        "sources": [{"path": "Cal.sol", "text": f"contract X {{ string id = '{case_id}'; }}"}],
    }
    return v6.build_identity(bundle, {"case_id": case_id, "project": project_id}, split="calibration")


def calibration_example(origin: dict | None = None) -> dict:
    origin = origin or identity()
    return {
        "id": "E-1", "rubric": "strict", "report_text": "Report says owner is public.",
        "reference_text": "Unauthorized owner update.", "decision": "matched",
        "explanation": "Both identify an unrestricted owner overwrite.", "reviewer": "reviewer-1",
        "source_evidence": [{"source_path": "Cal.sol", "start_line": 1, "end_line": 1,
                             "quote": "contract X { function f() public {} }"}],
        "review_result_sha256": "a" * 64, "origin": copy.deepcopy(origin),
    }


def library(examples: list | None = None) -> dict:
    return {"schema_version": 2, "version": "cal-v2", "examples": examples or []}


def matching_result(split: str = "calibration") -> dict:
    bundle = sample_bundle()
    return {
        "protocol_id": "actaint-evaluation-v6",
        "identity": v6.build_identity(bundle, {"case_id": bundle["case_id"], "project": "target"}, split),
        "matching_context": {
            "report_blocks": bundle["report_blocks"], "references": bundle["references"],
            "sources": bundle["sources"],
        },
        "matching_review_history": [
            {"review_type": "human", "reviewer": "reviewer-1", "decisions": [{
                "reference_id": "V-1", "rubric": "strict", "decision": "matched",
                "reason": "The report identifies the same unrestricted owner overwrite.",
                "category": "equivalent_analysis",
                "report_evidence": [{"block_id": "B-1", "quote": "replace owner"}],
                "source_evidence": [{"source_path": "C.sol", "start_line": 4, "end_line": 4,
                                     "quote": "owner = msg.sender;"}],
            }]},
            # Agent review records must never be exported as human calibration labels.
            {"review_type": "agent_source_review", "reviewer": "Codex agent", "decisions": [{
                "reference_id": "V-1", "rubric": "lenient", "decision": "matched",
                "reason": "Agent analysis.", "category": "equivalent_analysis",
                "report_evidence": [{"block_id": "B-1", "quote": "replace owner"}],
                "source_evidence": [{"source_path": "C.sol", "start_line": 4, "end_line": 4,
                                     "quote": "owner = msg.sender;"}],
            }]},
        ],
    }


def reference_card_doc(bundle: dict, report_text: str, review_type: str = "agent_source_review") -> dict:
    return {
        "schema_version": 1,
        "version": "cards-v1",
        "evidence_documents": [{"id": "orig-report", "sha256": source_hash(report_text), "text": report_text}],
        "cards": [{
            "reference_id": "V-1", "case_id": bundle["case_id"], "status": "reviewed",
            "review_type": review_type, "reviewer": "Codex agent source review",
            "authorization_boundary": "Only the current owner may change the owner field.",
            "sensitive_effect": "The owner controls mint and freeze operations.",
            "root_cause": "A public function overwrites owner without authorization.",
            "related_paths": ["set -> owner"], "preconditions": ["Constructor completed."],
            "fix_boundary": "Restrict the owner update to the intended initialization or authorized caller.",
            "source_evidence": [{"source_path": "C.sol", "start_line": 4, "end_line": 4,
                                 "quote": "owner = msg.sender;"}],
            "report_evidence": [{"document_id": "orig-report", "quote": "any caller"}],
        }],
    }


class SolidityFingerprintTests(unittest.TestCase):
    def test_ignores_comments_and_formatting_but_preserves_token_boundaries(self):
        left = "contract C{uint owner; function f() public{owner=msg.sender;}}"
        right = "// header\ncontract C { /* field */ uint owner ;\nfunction f ( ) public { owner = msg . sender ; } }"
        self.assertEqual(v6.normalized_solidity_fingerprint(left),
                         v6.normalized_solidity_fingerprint(right))
        self.assertNotEqual(v6.normalized_solidity_fingerprint("uint x;"),
                            v6.normalized_solidity_fingerprint("uintx;"))

    def test_comment_markers_inside_strings_are_preserved(self):
        self.assertNotEqual(v6.normalized_solidity_fingerprint('string x = "//";'),
                            v6.normalized_solidity_fingerprint('string x = "";'))

    def test_unterminated_comment_and_string_fail_closed(self):
        with self.assertRaises(ValueError):
            v6.normalized_solidity_fingerprint("contract C {/*")
        with self.assertRaises(ValueError):
            v6.normalized_solidity_fingerprint('string x = "open')


class IdentityAndCalibrationTests(unittest.TestCase):
    def test_identity_uses_snapshot_project_and_explicit_override(self):
        bundle = {"case_id": "case-1", "sources": [{"path": "A.sol", "text": "contract A {}"}]}
        snapshot = {"case_id": "case-1", "project": "Protocol A", "dataset": "C4"}
        derived = v6.build_identity(bundle, snapshot)
        self.assertEqual(derived["project_id"], "project:protocol a")
        overridden = v6.build_identity(bundle, snapshot, project_id="stable-id")
        self.assertEqual(overridden["project_id"], "explicit:stable-id")
        self.assertEqual(len(derived["source_fingerprints"]), 1)

    def test_same_project_across_distinct_audits_is_excluded(self):
        example_origin = identity()
        example_origin["project_id"] = "project:maia"
        example = calibration_example(example_origin)
        target_bundle = {
            "case_id": "maia-september-finding",
            "sources": [{"path": "Different.sol", "text": "contract Different { uint x; }"}],
        }
        target_snapshot = {"case_id": "maia-september-finding", "project": "Maia",
                           "audit": "Code4rena/2023-09-maia"}
        target = v6.build_identity(target_bundle, target_snapshot, split="test")
        self.assertEqual(target["project_id"], "project:maia")
        with self.assertRaisesRegex(ValueError, "same project"):
            v6.validate_examples_for_identity(library([example]), target)

    def test_project_name_precedes_address_and_audit_fallbacks(self):
        bundle = {"case_id": "case-1", "sources": [{"path": "A.sol", "text": "contract A {}"}]}
        named = v6.build_identity(bundle, {"project_name": "Maia", "address": "0xabc",
                                           "audit": "audit-2023-09"})
        self.assertEqual(named["project_id"], "project:maia")
        addressed = v6.build_identity(bundle, {"address": "0xAbC", "audit": "audit-2023-09"})
        self.assertEqual(addressed["project_id"], "address:0xabc")
        contest = v6.build_identity(bundle, {"audit": "Audit 2023-09"})
        self.assertEqual(contest["project_id"], "audit:audit 2023-09")

    def test_source_hash_mismatch_is_rejected(self):
        bundle = {"case_id": "case-1", "sources": [{"path": "A.sol", "text": "contract A {}",
                                                         "sha256": "0" * 64}]}
        with self.assertRaisesRegex(ValueError, "does not match"):
            v6.build_identity(bundle, {"project": "A"})

    def test_empty_library_needs_no_identity_but_nonempty_requires_project_id(self):
        empty = library()
        self.assertIs(v6.validate_examples_for_identity(empty, {}), empty)
        target = v6.build_identity({"case_id": "target", "sources": [{"text": "contract T {}"}]},
                                   None, split="test")
        with self.assertRaisesRegex(ValueError, "provide --project-id"):
            v6.validate_examples_for_identity(library([calibration_example()]), target)

    def test_calibration_split_is_mandatory_and_raw_judge_examples_rejected(self):
        example = calibration_example()
        bad = copy.deepcopy(example)
        bad["origin"]["split"] = "test"
        with self.assertRaisesRegex(ValueError, "calibration split"):
            v6.validate_examples(library([bad]))
        bad = copy.deepcopy(example)
        bad["reviewer"] = ""
        with self.assertRaises(ValueError):
            v6.validate_examples(library([bad]))

    def test_identity_filter_rejects_case_project_and_source_collisions(self):
        example = calibration_example()
        v6.validate_examples_for_identity(library([example]), identity(case_id="case-target",
                                                                        project_id="different-project"))
        with self.assertRaisesRegex(ValueError, "same case"):
            v6.validate_examples_for_identity(library([example]), identity(case_id="case-cal"))
        with self.assertRaisesRegex(ValueError, "same project"):
            v6.validate_examples_for_identity(library([example]), identity(case_id="other",
                                                                          project_id="project-cal"))
        target = identity(case_id="other", project_id="other-project")
        target["source_sha256"] = example["origin"]["source_sha256"]
        with self.assertRaisesRegex(ValueError, "identical source"):
            v6.validate_examples_for_identity(library([example]), target)
        target = identity(case_id="other", project_id="other-project")
        target["source_fingerprints"] = example["origin"]["source_fingerprints"]
        with self.assertRaisesRegex(ValueError, "normalized Solidity"):
            v6.validate_examples_for_identity(library([example]), target)

    def test_export_only_uses_human_reviews_from_calibration_split(self):
        result = matching_result()
        exported = v6.export_examples(result, "b" * 64, library(), "cal-v3")
        self.assertEqual(len(exported["examples"]), 1)
        self.assertEqual(exported["examples"][0]["origin"]["split"], "calibration")
        self.assertEqual(exported["examples"][0]["rubric"], "strict")
        with self.assertRaisesRegex(ValueError, "Only separately assigned calibration"):
            v6.export_examples(matching_result(split="test"), "b" * 64, library(), "cal-v3")

    def test_export_requires_verbatim_source_and_report_evidence(self):
        result = matching_result()
        result["matching_review_history"][0]["decisions"][0]["source_evidence"][0]["quote"] = "fabricated"
        with self.assertRaisesRegex(ValueError, "does not occur"):
            v6.export_examples(result, "b" * 64, library(), "cal-v3")
        result = matching_result()
        result["matching_review_history"][0]["decisions"][0]["report_evidence"][0]["quote"] = "fabricated"
        with self.assertRaisesRegex(ValueError, "verbatim"):
            v6.export_examples(result, "b" * 64, library(), "cal-v3")

    def test_export_uses_latest_human_decision_including_unresolved(self):
        result = matching_result()
        latest_unresolved = copy.deepcopy(result["matching_review_history"][0])
        latest_unresolved["decisions"][0].update(
            decision="unresolved", category="gt_issue", report_evidence=[], source_evidence=[])
        result["matching_review_history"].append(latest_unresolved)
        with self.assertRaisesRegex(ValueError, "No new eligible"):
            v6.export_examples(result, "b" * 64, library(), "cal-v3")

    def test_export_uses_latest_resolved_human_decision(self):
        result = matching_result()
        latest_not_matched = copy.deepcopy(result["matching_review_history"][0])
        latest_not_matched["decisions"][0].update(decision="not_matched", report_evidence=[])
        result["matching_review_history"].append(latest_not_matched)
        exported = v6.export_examples(result, "b" * 64, library(), "cal-v3")
        self.assertEqual(len(exported["examples"]), 1)
        self.assertEqual(exported["examples"][0]["decision"], "not_matched")
        self.assertEqual(exported["examples"][0]["report_text"],
                         "A public set function lets any caller replace owner.")

    def test_export_requires_v6_and_rejects_evidence_on_not_matched(self):
        result = matching_result()
        result["protocol_id"] = "actaint-evaluation-v5"
        with self.assertRaisesRegex(ValueError, "requires a v6 result"):
            v6.export_examples(result, "b" * 64, library(), "cal-v3")
        result = matching_result()
        result["matching_review_history"][0]["decisions"][0].update(
            decision="not_matched")
        with self.assertRaisesRegex(ValueError, "cannot claim report evidence"):
            v6.export_examples(result, "b" * 64, library(), "cal-v3")


class ReferenceCardTests(unittest.TestCase):
    def test_cards_use_independent_original_report_document(self):
        bundle = sample_bundle()
        original = "Incident report: any caller can reset the owner and then mint tokens."
        doc = reference_card_doc(bundle, original)
        self.assertIs(v6.validate_reference_cards(doc, bundle), doc)
        doc["cards"][0]["report_evidence"][0]["quote"] = bundle["report_blocks"][0]["text"]
        with self.assertRaisesRegex(ValueError, "does not occur in frozen original report"):
            v6.validate_reference_cards(doc, bundle)

    def test_source_citations_and_document_hashes_are_verified(self):
        bundle = sample_bundle()
        doc = reference_card_doc(bundle, "Original report any caller.")
        bad = copy.deepcopy(doc)
        bad["evidence_documents"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "does not match its frozen text"):
            v6.validate_reference_cards(bad, bundle)
        bad = copy.deepcopy(doc)
        bad["cards"][0]["source_evidence"][0]["quote"] = "not in source"
        with self.assertRaisesRegex(ValueError, "does not occur"):
            v6.validate_reference_cards(bad, bundle)

    def test_optional_original_report_file_is_hash_checked(self):
        bundle = sample_bundle()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "original.txt"
            report = "Original report any caller."
            path.write_text(report, encoding="utf-8")
            doc = reference_card_doc(bundle, report)
            doc["evidence_documents"][0]["path"] = "original.txt"
            v6.validate_reference_cards(doc, bundle, base_dir=directory)
            path.write_text("changed", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "file SHA-256"):
                v6.validate_reference_cards(doc, bundle, base_dir=directory)

    def test_draft_and_unknown_review_type_cannot_be_attached(self):
        bundle = sample_bundle()
        draft = v6.reference_card_template(bundle)
        with self.assertRaises(ValueError):
            v6.attach_reference_cards(bundle, draft)
        doc = reference_card_doc(bundle, "Original report any caller.", review_type="model_only")
        with self.assertRaisesRegex(ValueError, "review_type"):
            v6.attach_reference_cards(bundle, doc)

    def test_attach_preserves_frozen_reference_text_and_marks_quality(self):
        bundle = sample_bundle()
        original_description = bundle["references"][0]["description"]
        only_summary = v6.attach_reference_cards(bundle, None)
        self.assertEqual(only_summary["reference_quality"]["quality"], "summary_only")
        doc = reference_card_doc(bundle, "Original report any caller.")
        attached = v6.attach_reference_cards(bundle, doc)
        self.assertEqual(attached["references"][0]["description"], original_description)
        self.assertIn("structured_context", attached["references"][0])
        self.assertEqual(attached["reference_quality"]["quality"], "structured_reference_card_v1")
        self.assertNotIn("structured_context", bundle["references"][0])

    def test_partial_card_coverage_reports_per_reference_quality(self):
        bundle = sample_bundle()
        bundle["references"].append({"id": "V-2", "description": "Another frozen reference"})
        doc = reference_card_doc(bundle, "Original report any caller.")
        attached = v6.attach_reference_cards(bundle, doc)
        self.assertEqual(attached["reference_quality"]["quality"], "partial_reference_cards_v1")
        self.assertEqual(attached["reference_quality"]["per_reference"]["V-1"],
                         "structured_reference_card_v1")
        self.assertEqual(attached["reference_quality"]["per_reference"]["V-2"], "summary_only")


if __name__ == "__main__":
    unittest.main()
