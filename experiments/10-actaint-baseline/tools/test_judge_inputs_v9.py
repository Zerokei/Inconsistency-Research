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
sys.path.insert(0, str(Path(__file__).parent / "judge_v9_helpers"))
import case_metadata
import judge_inputs_v9 as v9
import llm_judge_v9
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
    finding["review"]["reviewed_content_sha256"] = v9._contract().content_hash(finding)
    return finding


class V9CompactReferenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.datasets = self.root / "datasets"
        self.case_id = "sample-v9"
        self.case_dir = self.datasets / "test_cases" / self.case_id
        self.description = self.case_dir / "description"
        (self.case_dir / "buggy").mkdir(parents=True)
        (self.description / "assets").mkdir(parents=True)
        self.source = "contract C {\n  address owner;\n  function set() public {\n    owner = msg.sender;\n  }\n}\n"
        (self.case_dir / "buggy/C.sol").write_text(self.source, encoding="utf-8")
        self.full_metadata = {
            "case_id": self.case_id, "title": "sample", "project": "Sample", "dataset": "C4", "audit": "A",
            "severity": "High", "sources": [{
                "path": "../buggy/C.sol", "sha256": sha(self.source),
                "line_count": len(self.source.splitlines()),
                "source_origin": "datasets/raw/sample/C.sol", "source_provenance": "dataset",
                "source_flags": [], "reviewed_snippets": [{"start": 4, "end": 4,
                    "sha256": sha(self.source), "source_path": "datasets/test_cases/sample-v9/buggy/C.sol"}],
            }],
            "source_records": {"identity": {"functionDisplay": "set"}, "raw_metadata": [{"URL": "https://example.invalid"}]},
            "fixed_version": {"schema_version": 1, "status": "not_found", "search_log": []},
            "evaluation_reference": {"schema_version": 1, "revision": 1,
                                     "findings": [reference_finding(self.source)]},
        }
        self.case_json, self.details = case_metadata.split_metadata(self.full_metadata)
        self.assertEqual(self.case_json["metadata_schema_version"], 3)
        self.assertEqual(self.case_json["sources"], [{key: self.full_metadata["sources"][0][key]
                         for key in ("path", "sha256", "line_count")}])
        source_detail = json.loads(self.details["assets/source-records.json"])
        self.assertEqual(source_detail["metadata_schema_version"], 3)
        self.assertEqual(source_detail["records"], self.full_metadata["source_records"])
        self.assertEqual(source_detail["sources"], self.full_metadata["sources"])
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
                    "evaluation_reference": v9._contract().summary(self.full_metadata["evaluation_reference"]),
                    "source_files": [{"path": f"datasets/test_cases/{self.case_id}/buggy/C.sol",
                                      "sha256": sha(self.source)}],
                    "assets": [{"path": f"datasets/test_cases/{self.case_id}/description/{relative}",
                                "sha256": sha(content), "bytes": len(content)}
                               for relative, content in self.details.items()]}
        self.manifest_path = self.datasets / "manifest.json"
        self._write_manifest()
        self.bundle = {"case_id": self.case_id, "detector_run_id": "run-v9", "report_blocks": [],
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
        captured, snapshot = v9.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        self.assertEqual(captured["references"][0]["description"],
                         self.full_metadata["evaluation_reference"]["findings"][0]["description"])
        self.assertEqual(captured["gt_readiness"]["status"], "ready")
        self.assertEqual({item["path"] for item in snapshot["metadata_details"]},
                         {"assets/source-records.json", "assets/fixed-version.json", "assets/evaluation-reference.json"})
        self.assertEqual(len(snapshot["metadata_details"]), 3)
        expanded = case_metadata.expand_metadata(self.case_json, self.case_dir, self.row)
        self.assertEqual(expanded["sources"], self.full_metadata["sources"])
        self.assertEqual(expanded["source_records"], self.full_metadata["source_records"])
        self.assertNotIn("source_records", json.dumps(captured["references"], ensure_ascii=False))
        helper_dir = self.root / "portable-runner"
        helper_dir.mkdir()
        frozen_helpers = Path(__file__).parent / "judge_v9_helpers"
        shutil.copyfile(frozen_helpers / "case_metadata.py", helper_dir / "case_metadata.py")
        shutil.copyfile(frozen_helpers / "evaluation_reference_contract_v1.py",
                        helper_dir / "evaluation_reference_contract_v1.py")
        self.manifest_path.unlink()
        shutil.rmtree(self.case_dir)
        rebuilt = v9.verify_reference_snapshot(captured, snapshot, helper_dir=helper_dir)
        self.assertEqual(rebuilt["references"], captured["references"])
        self.assertEqual(rebuilt["gt_readiness"], captured["gt_readiness"])

    def test_tampered_external_detail_rejected_offline(self):
        captured, snapshot = v9.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        altered = copy.deepcopy(snapshot)
        altered["metadata_details"][0]["text"] += "tamper"
        with self.assertRaisesRegex(ValueError, "Metadata detail hash mismatch"):
            v9.verify_reference_snapshot(captured, altered)

    def test_manifest_asset_mismatch_fails_capture(self):
        self.row["assets"][0]["sha256"] = "0" * 64
        self._write_manifest()
        with self.assertRaisesRegex(ValueError, "manifest SHA-256/bytes"):
            v9.capture_references(self.bundle, self.manifest_path, ["source_checked"])

    def test_inline_judge_summary_must_match_full_reference_asset(self):
        self.case_json["evaluation_reference"]["judge"][0]["description"] = "tampered inline fact"
        self.metadata_path.write_bytes(case_metadata.json_bytes(self.case_json))
        self.row["case_json_sha256"] = sha(self.metadata_path.read_bytes())
        self.row["metadata_sha256"] = self.row["case_json_sha256"]
        self._write_manifest()
        with self.assertRaisesRegex(ValueError, "inline Judge 事实"):
            v9.capture_references(self.bundle, self.manifest_path, ["source_checked"])


    def test_inline_source_index_must_match_source_records_envelope(self):
        self.case_json["sources"][0]["sha256"] = "0" * 64
        self.metadata_path.write_bytes(case_metadata.json_bytes(self.case_json))
        self.row["case_json_sha256"] = sha(self.metadata_path.read_bytes())
        self.row["metadata_sha256"] = self.row["case_json_sha256"]
        self._write_manifest()
        with self.assertRaisesRegex(ValueError, "inline sources 索引"):
            v9.capture_references(self.bundle, self.manifest_path, ["source_checked"])

    def test_source_records_full_index_is_frozen_and_consistent(self):
        relative = "assets/source-records.json"
        detail_path = self.description / relative
        detail = json.loads(detail_path.read_text(encoding="utf-8"))
        detail["sources"][0]["sha256"] = "0" * 64
        raw = case_metadata.json_bytes(detail)
        detail_path.write_bytes(raw)
        record = next(item for item in self.row["assets"] if item["path"].endswith("/" + relative))
        record.update({"sha256": sha(raw), "bytes": len(raw)})
        self._write_manifest()
        with self.assertRaisesRegex(ValueError, "inline sources 索引"):
            v9.capture_references(self.bundle, self.manifest_path, ["source_checked"])

    def test_external_reference_summary_matches_v7_projection(self):
        captured, _ = v9.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        finding = self.full_metadata["evaluation_reference"]["findings"][0]
        expected = v9._contract().judge_projection(finding)
        expected["structured_context"]["locations"][0]["path"] = "C.sol"
        expected["structured_context"]["evidence"][0]["path"] = "C.sol"
        self.assertEqual(captured["references"][0], expected)

    def test_host_runner_allows_default_output(self):
        llm_judge_v9.require_portable_output(None)
        llm_judge_v7.require_portable_output(None)

    def test_prepared_runner_verifies_portably_from_its_own_files(self):
        bundle, snapshot = v9.capture_references(self.bundle, self.manifest_path, ["source_checked"])
        bundle["identity"] = llm_judge_v9.build_identity(bundle, snapshot["snapshot_case"], split="test")
        calibration_path = llm_judge_v9.DEFAULT_EXAMPLES
        calibration_bytes = calibration_path.read_bytes()
        library = llm_judge_v9.validate_examples(json.loads(calibration_bytes))
        llm_judge_v9.validate_examples_for_identity(library, bundle["identity"])
        bundle["calibration"] = {"version": library["version"],
                                 "sha256": hashlib.sha256(calibration_bytes).hexdigest(),
                                 "examples": copy.deepcopy(library["examples"])}

        prepared = self.root / "portable-v9-prepared"
        (prepared / "prompts").mkdir(parents=True)
        (prepared / "schemas").mkdir()
        (prepared / "runner").mkdir()
        llm_judge_v9.save(prepared / "bundle.json", bundle)
        llm_judge_v9.save(prepared / "reference-snapshot.json", snapshot)
        shutil.copyfile(llm_judge_v9.PROTOCOL, prepared / "protocol.json")
        (prepared / "calibration-examples.json").write_bytes(calibration_bytes)
        for filename in (*llm_judge_v9.STAGES.values(), *llm_judge_v9.PROMPT_AUXILIARY):
            shutil.copyfile(llm_judge_v9.PROMPTS / filename, prepared / "prompts" / filename)
        for stage in llm_judge_v9.STAGES:
            shutil.copyfile(llm_judge_v9.SCHEMAS / f"{stage}.json", prepared / "schemas" / f"{stage}.json")
        for filename, source in llm_judge_v9.code_sources().items():
            shutil.copyfile(source, prepared / "runner" / filename)
        files = {path.relative_to(prepared).as_posix(): llm_judge_v9.digest(path)
                 for path in sorted(prepared.rglob("*")) if path.is_file()}
        llm_judge_v9.save(prepared / "prepared.json", {
            "schema_version": 4, "protocol_id": llm_judge_v9.PROTOCOL_ID,
            "status": "prepared_no_inference", "files_sha256": files, "model_calls": 0,
            "case_id": bundle["case_id"], "default_model": llm_judge_v9.DEFAULT_MODEL,
            "default_reasoning_effort": "high", "maximum_tasks_without_retries": llm_judge_v9.TASK_FORMULA,
            "primary_rubric": "strict", "auxiliary_rubric": "lenient", "identity": bundle["identity"],
            "gt_readiness": bundle["gt_readiness"], "review_distribution": llm_judge_v9.review_distribution(bundle),
            "reference_source": "case.json compact metadata v3; hash-bound external details; frozen snapshot; no fallback",
            "reference_snapshot_sha256": llm_judge_v9.digest(prepared / "reference-snapshot.json"),
            "calibration_version": library["version"], "calibration_sha256": hashlib.sha256(calibration_bytes).hexdigest(),
        })

        runner = prepared / "runner/llm_judge_v9.py"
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
