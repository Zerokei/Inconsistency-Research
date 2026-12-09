from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import judge_inputs_v7 as v7


def sha(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def reference_finding(source: str, *, identifier: str = "V-1", status: str = "source_checked",
                      source_path: str = "buggy/C.sol", line: int = 4,
                      quote: str = "    owner = msg.sender;") -> dict:
    finding = {
        "id": identifier,
        "description": f"新的参考 {identifier}：公开入口覆盖 owner，调用者因此取得后续管理能力。",
        "source_scope": {"files": [{"path": source_path, "sha256": sha(source)}],
                         "deployment": {"chain": None, "address": None, "block_number": None,
                                         "contract_role": "unknown"}},
        "locations": [{"path": source_path, "contract": "C", "function": "set()",
                       "start_line": line, "end_line": line, "role": "root_cause"}],
        "evidence": [{"id": "E-code", "kind": "source", "path": source_path,
                      "sha256": sha(source), "capture_scope": "full_document", "origin_url": None,
                      "start_line": line, "end_line": line, "quote": quote,
                      "supports": ["root_cause", "path"]}],
        "qualifications": [],
        "review": {"status": status, "review_type": "agent_source_review", "reviewer": "Codex agent",
                   "reviewed_at": "2026-10-29T00:00:00Z", "reviewed_content_sha256": None,
                   "note": "源码核验"},
    }
    contract = v7._contract()
    finding["review"]["reviewed_content_sha256"] = contract.content_hash(finding)
    return finding


class V7ReferenceInputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.data = self.root / "datasets"
        self.case_id = "sample-case"
        self.case_dir = self.data / "test_cases" / self.case_id
        (self.case_dir / "buggy").mkdir(parents=True)
        self.source = "contract C {\n  address owner;\n  function set() public {\n    owner = msg.sender;\n  }\n}\n"
        (self.case_dir / "buggy/C.sol").write_text(self.source, encoding="utf-8")
        self.manifest_path = self.data / "manifest.json"
        self.metadata_path = self.case_dir / "description/case.json"
        self.metadata_path.parent.mkdir(parents=True)
        self.case_json = {"case_id": self.case_id, "title": "sample", "ground_truth": {"summary": "OLD SUMMARY SHOULD NEVER APPEAR",
                                                                   "reason": "OLD REASON"},
                          "evaluation_reference": {"schema_version": 1, "revision": 1,
                                                   "findings": [reference_finding(self.source)]}}
        self.row = {"case_id": self.case_id, "status": "classified",
                    "directory": f"datasets/test_cases/{self.case_id}",
                    "case_json": f"datasets/test_cases/{self.case_id}/description/case.json",
                    "case_json_sha256": "", "metadata_sha256": "", "project": "Sample", "dataset": "C4", "audit": "A",
                    "evaluation_reference": {},
                    "source_files": [{"path": f"datasets/test_cases/{self.case_id}/buggy/C.sol",
                                      "sha256": sha(self.source)}]}
        self._write_metadata_manifest()
        self.bundle = self._detector_bundle()

    def tearDown(self):
        self.temp.cleanup()

    def _write_metadata_manifest(self):
        if "evaluation_reference" in self.case_json:
            self.row["evaluation_reference"] = v7._contract().summary(self.case_json["evaluation_reference"])
        self.metadata_path.write_text(json.dumps(self.case_json, ensure_ascii=False), encoding="utf-8")
        self.row["case_json_sha256"] = sha(self.metadata_path.read_bytes())
        self.row["metadata_sha256"] = self.row["case_json_sha256"]
        self._write_manifest_only()

    def _write_manifest_only(self):
        self.manifest_path.write_text(json.dumps({"cases": [self.row]}, ensure_ascii=False), encoding="utf-8")

    def _detector_bundle(self):
        return {"case_id": self.case_id, "detector_run_id": "run-1", "report_blocks": [],
                "sources": [{"path": "C.sol", "sha256": sha(self.source), "text": self.source}],
                "provenance": {"detector_manifest_sha256": "a" * 64,
                               "detector_result_sha256": "b" * 64,
                               "source_index_sha256": "c" * 64}}

    def test_new_description_replaces_old_gt_and_maps_source_scope(self):
        captured, snapshot = v7.capture_references(self.bundle, self.manifest_path,
                                                   ["human_reviewed", "source_checked"])
        self.assertEqual(captured["gt_readiness"], {"status": "ready", "total": 1, "accepted": 1,
                         "withheld": 0, "accepted_review_statuses": ["human_reviewed", "source_checked"]})
        self.assertEqual(captured["references"][0]["description"], self.case_json["evaluation_reference"]["findings"][0]["description"])
        self.assertNotIn("OLD SUMMARY", json.dumps(captured["references"], ensure_ascii=False))
        context = captured["references"][0]["structured_context"]
        self.assertEqual(context["locations"][0]["path"], "C.sol")
        self.assertEqual(context["evidence"][0]["path"], "C.sol")
        self.assertEqual(snapshot["dataset_manifest"]["sha256"], sha(snapshot["dataset_manifest"]["text"]))

    def test_multiple_findings_are_individual_references(self):
        second = reference_finding(self.source, identifier="V-2")
        second["description"] = "第二个 finding 的独立参考。"
        contract = v7._contract()
        second["review"]["reviewed_content_sha256"] = contract.content_hash(second)
        self.case_json["evaluation_reference"]["findings"].append(second)
        self._write_metadata_manifest()
        captured, _ = v7.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        self.assertEqual([item["id"] for item in captured["references"]], ["V-1", "V-2"])
        self.assertEqual(captured["gt_readiness"]["total"], 2)

    def test_mixed_and_all_withheld_are_readiness_only_not_findings(self):
        disputed = reference_finding(self.source, identifier="V-2", status="disputed")
        self.case_json["evaluation_reference"]["findings"].append(disputed)
        self._write_metadata_manifest()
        mixed, snapshot = v7.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        self.assertEqual(mixed["gt_readiness"]["status"], "partial")
        self.assertEqual(mixed["reference_registry"][1]["review_status"], "disputed")
        self.assertFalse(mixed["reference_registry"][1]["admitted"])
        self.assertEqual(len(mixed["references"]), 1)
        all_withheld, _ = v7.capture_references(self.bundle, self.manifest_path, ["human_reviewed"])
        self.assertEqual(all_withheld["gt_readiness"]["status"], "not_ready")
        self.assertEqual(all_withheld["references"], [])

    def test_scope_mismatch_withholds_finding_and_is_registered(self):
        self.case_json["evaluation_reference"]["findings"][0]["locations"][0]["path"] = "buggy/NotInput.sol"
        contract = v7._contract()
        finding = self.case_json["evaluation_reference"]["findings"][0]
        finding["review"]["reviewed_content_sha256"] = contract.content_hash(finding)
        # Include the referenced file so integrity validation succeeds; it is not detector input.
        (self.case_dir / "buggy/NotInput.sol").write_text(self.source, encoding="utf-8")
        finding["source_scope"]["files"].append({"path": "buggy/NotInput.sol", "sha256": sha(self.source)})
        finding["evidence"][0]["path"] = "buggy/NotInput.sol"
        finding["review"]["reviewed_content_sha256"] = contract.content_hash(finding)
        self.row["source_files"].append({"path": f"datasets/test_cases/{self.case_id}/buggy/NotInput.sol",
                                         "sha256": sha(self.source)})
        self._write_metadata_manifest()
        captured, _ = v7.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        self.assertEqual(captured["references"], [])
        self.assertIn("scope_mismatch", captured["reference_registry"][0]["withheld_reasons"][0])

    def test_same_detector_path_with_different_sha_is_a_scope_conflict(self):
        changed = self.source.replace("owner = msg.sender;", "owner = address(0);")
        (self.case_dir / "buggy/C.sol").write_text(changed, encoding="utf-8")
        finding = self.case_json["evaluation_reference"]["findings"][0]
        finding["source_scope"]["files"][0]["sha256"] = sha(changed)
        finding["evidence"][0].update({"sha256": sha(changed), "quote": "    owner = address(0);"})
        finding["review"]["reviewed_content_sha256"] = v7._contract().content_hash(finding)
        self.row["source_files"][0]["sha256"] = sha(changed)
        self._write_metadata_manifest()
        captured, _ = v7.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        self.assertEqual(captured["references"], [])
        reasons = captured["reference_registry"][0]["withheld_reasons"]
        self.assertTrue(any("scope_conflict" in reason for reason in reasons))

    def test_missing_reference_and_bad_allowlist_fail_closed(self):
        del self.case_json["evaluation_reference"]
        self._write_metadata_manifest()
        with self.assertRaisesRegex(ValueError, "no legacy summary/reason fallback"):
            v7.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        with self.assertRaisesRegex(ValueError, "only source_checked/human_reviewed"):
            v7.capture_references(self.bundle, self.manifest_path, ["disputed"])

    def test_case_identity_and_manifest_paths_are_bound_before_metadata_read(self):
        self.case_json["case_id"] = "some-other-case"
        self._write_metadata_manifest()
        with self.assertRaisesRegex(ValueError, "case.json case_id differs"):
            v7.capture_references(self.bundle, self.manifest_path, ["source_checked"])

        self.case_json["case_id"] = self.case_id
        self._write_metadata_manifest()
        self.row["case_json"] = f"datasets/test_cases/{self.case_id}/description/../../../../excluded_cases/other/description/case.json"
        self._write_manifest_only()
        with self.assertRaisesRegex(ValueError, "not the canonical target case path"):
            v7.capture_references(self.bundle, self.manifest_path, ["source_checked"])

    def test_stale_reference_registry_and_metadata_hash_alias_are_rejected(self):
        self._write_metadata_manifest()
        self.row["evaluation_reference"]["sha256"] = "0" * 64
        self._write_manifest_only()
        with self.assertRaisesRegex(ValueError, "summary is stale or inconsistent"):
            v7.capture_references(self.bundle, self.manifest_path, ["source_checked"])

        self._write_metadata_manifest()
        self.row["metadata_sha256"] = "f" * 64
        self._write_manifest_only()
        with self.assertRaisesRegex(ValueError, "aliases disagree"):
            v7.capture_references(self.bundle, self.manifest_path, ["source_checked"])

    def test_stale_hash_path_and_quote_are_rejected(self):
        variants = []
        bad_hash = copy.deepcopy(self.case_json)
        bad_hash["evaluation_reference"]["findings"][0]["evidence"][0]["sha256"] = "0" * 64
        variants.append(bad_hash)
        bad_path = copy.deepcopy(self.case_json)
        bad_path["evaluation_reference"]["findings"][0]["source_scope"]["files"][0]["path"] = "buggy/../C.sol"
        variants.append(bad_path)
        bad_quote = copy.deepcopy(self.case_json)
        bad_quote["evaluation_reference"]["findings"][0]["evidence"][0]["quote"] = "owner = nobody;"
        variants.append(bad_quote)
        for case_json in variants:
            with self.subTest(case_json=case_json):
                self.case_json = case_json
                self._write_metadata_manifest()
                with self.assertRaises(ValueError):
                    v7.capture_references(self.bundle, self.manifest_path, ["source_checked"])

    def test_snapshot_tamper_and_offline_portability(self):
        captured, snapshot = v7.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        verified = v7.verify_reference_snapshot(captured, snapshot)
        self.assertEqual(verified["references"], captured["references"])
        # Verification stays valid when the mutable dataset files are removed.
        self.manifest_path.unlink()
        self.metadata_path.unlink()
        (self.case_dir / "buggy/C.sol").unlink()
        self.assertEqual(v7.verify_reference_snapshot(captured, snapshot)["gt_readiness"], captured["gt_readiness"])
        altered = copy.deepcopy(snapshot)
        altered["frozen_files"][0]["text"] += "tamper"
        with self.assertRaisesRegex(ValueError, "Frozen file hash mismatch"):
            v7.verify_reference_snapshot(captured, altered)
        altered = copy.deepcopy(captured)
        altered["references"][0]["description"] = "silently modified"
        with self.assertRaisesRegex(ValueError, "differs from reference snapshot"):
            v7.verify_reference_snapshot(altered, snapshot)

    def test_projection_is_recursive_allowlist(self):
        captured, _ = v7.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        projected = captured["references"][0]
        self.assertEqual(set(projected), {"id", "description", "structured_context"})
        text = json.dumps(projected, ensure_ascii=False)
        for forbidden in ("reviewed_content_sha256", "reviewer", "source_checked", "ground_truth", "reason"):
            self.assertNotIn(forbidden, text)
        self.assertNotIn("review", projected["structured_context"])

    def test_detector_loader_keeps_old_summary_out_of_bundle(self):
        experiment = self.root / "experiment"
        run = self.root / "detector-run"
        (experiment / "evaluation").mkdir(parents=True)
        (experiment / "inputs").mkdir(parents=True)
        (run / "input").mkdir(parents=True)
        (run / "output").mkdir()
        detector_path = f"datasets/test_cases/{self.case_id}/buggy/C.sol"
        old_row = {"case_id": self.case_id, "status": "classified",
                   "directory": f"datasets/test_cases/{self.case_id}",
                   "ground_truth": {"summary": "OLD SUMMARY SHOULD NEVER APPEAR", "reason": "old reason"}}
        old_snapshot = {"cases": [old_row]}
        snapshot_path = experiment / "evaluation/dataset-manifest.snapshot.json"
        snapshot_path.write_text(json.dumps(old_snapshot), encoding="utf-8")
        snapshot_hash = sha(snapshot_path.read_bytes())
        index = {"dataset_manifest_sha256": snapshot_hash,
                 "cases": [{"case_id": self.case_id, "source_files": [{"path": detector_path,
                             "sha256": sha(self.source), "input_disposition": "protocol_source"}]}]}
        index_path = experiment / "inputs/source-index.json"
        index_path.write_text(json.dumps(index), encoding="utf-8")
        index_hash = sha(index_path.read_bytes())
        (run / "input/C.sol").write_text(self.source, encoding="utf-8")
        run_manifest = {"mode": "detect", "case_id": self.case_id, "run_id": "run-loader",
                        "dataset_manifest_sha256": snapshot_hash, "source_index_sha256": index_hash,
                        "sources": [{"path": detector_path, "sha256": sha(self.source)}],
                        "compiler_version": "0.8.20"}
        (run / "manifest.json").write_text(json.dumps(run_manifest), encoding="utf-8")
        (run / "host-status.json").write_text(json.dumps({"status": "completed", "exit_code": 0}), encoding="utf-8")
        (run / "output/result.json").write_text(json.dumps({"mode": "detect", "status": "completed",
                                      "issues": [], "contracts": [], "calls": []}), encoding="utf-8")
        loaded = v7.load_detector_bundle(run, experiment)
        self.assertEqual(loaded["references"], [])
        self.assertNotIn("ground_truth", json.dumps(loaded, ensure_ascii=False))
        self.assertNotIn("OLD SUMMARY", json.dumps(loaded, ensure_ascii=False))
        self.assertNotIn("reference_snapshot", loaded["provenance"])


if __name__ == "__main__":
    unittest.main()
