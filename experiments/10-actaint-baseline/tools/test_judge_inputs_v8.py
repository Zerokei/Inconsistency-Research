from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / "judge_v8_helpers"))
import case_metadata
import judge_inputs_v8 as v8
import llm_judge_v8
import llm_judge_v7


def sha(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def reference_finding(source: str) -> dict:
    finding = {
        "id": "V-1",
        "description": "公开入口覆盖 owner，调用者因此取得后续管理能力。",
        "source_scope": {"files": [{"path": "buggy/C.sol", "sha256": sha(source)}],
                         "deployment": {"chain": None, "address": None, "block_number": None,
                                        "contract_role": "unknown"}},
        "locations": [{"path": "buggy/C.sol", "contract": "C", "function": "set()",
                       "start_line": 4, "end_line": 4, "role": "root_cause"}],
        "evidence": [{"id": "E-code", "kind": "source", "path": "buggy/C.sol",
                      "sha256": sha(source), "capture_scope": "full_document", "origin_url": None,
                      "start_line": 4, "end_line": 4, "quote": "    owner = msg.sender;",
                      "supports": ["root_cause", "path"]}],
        "qualifications": [{"kind": "inference", "statement": "后续管理能力取决于 owner 门控。",
                            "affects": "impact", "evidence_ids": ["E-code"]}],
        "review": {"status": "source_checked", "review_type": "agent_source_review",
                   "reviewer": "Codex agent", "reviewed_at": "2026-10-29T00:00:00Z",
                   "reviewed_content_sha256": None, "note": "源码核验"},
    }
    finding["review"]["reviewed_content_sha256"] = v8._contract().content_hash(finding)
    return finding


class V8CompactReferenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.datasets = self.root / "datasets"
        self.case_id = "sample-v8"
        self.case_dir = self.datasets / "test_cases" / self.case_id
        self.description = self.case_dir / "description"
        (self.case_dir / "buggy").mkdir(parents=True)
        (self.description / "assets").mkdir(parents=True)
        self.source = "contract C {\n  address owner;\n  function set() public {\n    owner = msg.sender;\n  }\n}\n"
        (self.case_dir / "buggy/C.sol").write_text(self.source, encoding="utf-8")
        self.full_metadata = {
            "case_id": self.case_id, "title": "sample", "project": "Sample", "dataset": "C4", "audit": "A",
            "severity": "High", "sources": [],
            "source_records": {"identity": {"functionDisplay": "set"}, "raw_metadata": [{"URL": "https://example.invalid"}]},
            "fixed_version": {"schema_version": 1, "status": "not_found", "search_log": []},
            "evaluation_reference": {"schema_version": 1, "revision": 1,
                                     "findings": [reference_finding(self.source)]},
        }
        self.case_json, self.details = case_metadata.split_metadata(self.full_metadata)
        for relative, content in self.details.items():
            target = self.description / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        self.metadata_path = self.description / "case.json"
        self.metadata_path.write_bytes(case_metadata.json_bytes(self.case_json))
        self.row = {"case_id": self.case_id, "status": "classified",
                    "directory": f"datasets/test_cases/{self.case_id}",
                    "case_json": f"datasets/test_cases/{self.case_id}/description/case.json",
                    "case_json_sha256": sha(self.metadata_path.read_bytes()),
                    "metadata_sha256": sha(self.metadata_path.read_bytes()),
                    "project": "Sample", "dataset": "C4", "audit": "A",
                    "evaluation_reference": v8._contract().summary(self.full_metadata["evaluation_reference"]),
                    "source_files": [{"path": f"datasets/test_cases/{self.case_id}/buggy/C.sol",
                                      "sha256": sha(self.source)}],
                    "assets": [{"path": f"datasets/test_cases/{self.case_id}/description/{relative}",
                                "sha256": sha(content), "bytes": len(content)}
                               for relative, content in self.details.items()]}
        self.manifest_path = self.datasets / "manifest.json"
        self._write_manifest()
        self.bundle = {"case_id": self.case_id, "detector_run_id": "run-v8", "report_blocks": [],
                       "sources": [{"path": "C.sol", "sha256": sha(self.source), "text": self.source}],
                       "references": [], "reference_registry": [],
                       "gt_readiness": {"status": "not_ready", "total": 0, "accepted": 0,
                                        "withheld": 0, "accepted_review_statuses": []},
                       "provenance": {"detector_manifest_sha256": "a" * 64,
                                      "detector_result_sha256": "b" * 64,
                                      "source_index_sha256": "c" * 64}}

    def tearDown(self):
        self.temp.cleanup()

    def _write_manifest(self):
        self.manifest_path.write_text(json.dumps({"cases": [self.row]}, ensure_ascii=False), encoding="utf-8")

    def test_compact_metadata_capture_and_portable_snapshot_roundtrip(self):
        captured, snapshot = v8.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        self.assertEqual(captured["references"][0]["description"],
                         self.full_metadata["evaluation_reference"]["findings"][0]["description"])
        self.assertEqual(captured["gt_readiness"]["status"], "ready")
        self.assertEqual({item["path"] for item in snapshot["metadata_details"]},
                         {"assets/source-records.json", "assets/fixed-version.json", "assets/evaluation-reference.json"})
        self.assertNotIn("source_records", json.dumps(captured["references"], ensure_ascii=False))
        helper_dir = self.root / "portable-runner"
        helper_dir.mkdir()
        frozen_helpers = Path(__file__).parent / "judge_v8_helpers"
        shutil.copyfile(frozen_helpers / "case_metadata.py", helper_dir / "case_metadata.py")
        shutil.copyfile(frozen_helpers / "evaluation_reference_contract_v1.py",
                        helper_dir / "evaluation_reference_contract_v1.py")
        self.manifest_path.unlink()
        shutil.rmtree(self.case_dir)
        rebuilt = v8.verify_reference_snapshot(captured, snapshot, helper_dir=helper_dir)
        self.assertEqual(rebuilt["references"], captured["references"])
        self.assertEqual(rebuilt["gt_readiness"], captured["gt_readiness"])

    def test_tampered_external_detail_rejected_offline(self):
        captured, snapshot = v8.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        altered = copy.deepcopy(snapshot)
        altered["metadata_details"][0]["text"] += "tamper"
        with self.assertRaisesRegex(ValueError, "Metadata detail hash mismatch"):
            v8.verify_reference_snapshot(captured, altered)

    def test_manifest_asset_mismatch_fails_capture(self):
        self.row["assets"][0]["sha256"] = "0" * 64
        self._write_manifest()
        with self.assertRaisesRegex(ValueError, "manifest SHA-256/bytes"):
            v8.capture_references(self.bundle, self.manifest_path, ["source_checked"])

    def test_inline_judge_summary_must_match_full_reference_asset(self):
        self.case_json["evaluation_reference"]["judge"][0]["description"] = "tampered inline fact"
        self.metadata_path.write_bytes(case_metadata.json_bytes(self.case_json))
        self.row["case_json_sha256"] = sha(self.metadata_path.read_bytes())
        self.row["metadata_sha256"] = self.row["case_json_sha256"]
        self._write_manifest()
        with self.assertRaisesRegex(ValueError, "inline Judge 事实"):
            v8.capture_references(self.bundle, self.manifest_path, ["source_checked"])

    def test_external_reference_summary_matches_v7_projection(self):
        captured, _ = v8.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        finding = self.full_metadata["evaluation_reference"]["findings"][0]
        expected = v8._contract().judge_projection(finding)
        expected["structured_context"]["locations"][0]["path"] = "C.sol"
        expected["structured_context"]["evidence"][0]["path"] = "C.sol"
        self.assertEqual(captured["references"][0], expected)

    def test_host_runner_allows_default_output(self):
        llm_judge_v8.require_portable_output(None)
        llm_judge_v7.require_portable_output(None)

    def test_prepared_runner_verifies_portably_from_its_own_files(self):
        bundle, snapshot = v8.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        bundle["identity"] = llm_judge_v8.build_identity(bundle, snapshot["snapshot_case"], split="test")
        calibration_path = llm_judge_v8.DEFAULT_EXAMPLES
        calibration_bytes = calibration_path.read_bytes()
        library = llm_judge_v8.validate_examples(json.loads(calibration_bytes))
        llm_judge_v8.validate_examples_for_identity(library, bundle["identity"])
        bundle["calibration"] = {"version": library["version"],
                                 "sha256": hashlib.sha256(calibration_bytes).hexdigest(),
                                 "examples": copy.deepcopy(library["examples"])}

        prepared = self.root / "portable-v8-prepared"
        (prepared / "prompts").mkdir(parents=True)
        (prepared / "schemas").mkdir()
        (prepared / "runner").mkdir()
        llm_judge_v8.save(prepared / "bundle.json", bundle)
        llm_judge_v8.save(prepared / "reference-snapshot.json", snapshot)
        shutil.copyfile(llm_judge_v8.PROTOCOL, prepared / "protocol.json")
        (prepared / "calibration-examples.json").write_bytes(calibration_bytes)
        for filename in (*llm_judge_v8.STAGES.values(), *llm_judge_v8.PROMPT_AUXILIARY):
            shutil.copyfile(llm_judge_v8.PROMPTS / filename, prepared / "prompts" / filename)
        for stage in llm_judge_v8.STAGES:
            shutil.copyfile(llm_judge_v8.SCHEMAS / f"{stage}.json", prepared / "schemas" / f"{stage}.json")
        for filename, source in llm_judge_v8.code_sources().items():
            shutil.copyfile(source, prepared / "runner" / filename)
        files = {path.relative_to(prepared).as_posix(): llm_judge_v8.digest(path)
                 for path in sorted(prepared.rglob("*")) if path.is_file()}
        llm_judge_v8.save(prepared / "prepared.json", {
            "schema_version": 4, "protocol_id": llm_judge_v8.PROTOCOL_ID,
            "status": "prepared_no_inference", "files_sha256": files, "model_calls": 0,
            "case_id": bundle["case_id"], "default_model": llm_judge_v8.DEFAULT_MODEL,
            "default_reasoning_effort": "high", "maximum_tasks_without_retries": llm_judge_v8.TASK_FORMULA,
            "primary_rubric": "strict", "auxiliary_rubric": "lenient", "identity": bundle["identity"],
            "gt_readiness": bundle["gt_readiness"], "review_distribution": llm_judge_v8.review_distribution(bundle),
            "reference_source": "case.json compact metadata v2; hash-bound external details; frozen snapshot; no fallback",
            "reference_snapshot_sha256": llm_judge_v8.digest(prepared / "reference-snapshot.json"),
            "calibration_version": library["version"], "calibration_sha256": hashlib.sha256(calibration_bytes).hexdigest(),
        })

        runner = prepared / "runner/llm_judge_v8.py"
        portable_env = os.environ.copy()
        portable_env.pop("PYTHONPATH", None)
        portable_env.pop("PYTHONHOME", None)
        completed = subprocess.run([sys.executable, str(runner), "verify", "--prepared", str(prepared)],
                                   cwd=self.root, env=portable_env, capture_output=True, text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["case_id"], self.case_id)
        self.assertEqual(result["model_calls"], 0)


if __name__ == "__main__":
    unittest.main()
