import importlib.util
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "workbench.py"
SPEC = importlib.util.spec_from_file_location("dataset_workbench_provenance", MODULE_PATH)
wb = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(wb)


class FixedProvenanceV2Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.data = self.root / "datasets"
        self.old = (wb.ROOT, wb.DATA)
        wb.ROOT = self.root
        wb.DATA = self.data
        self.case_dir = self.data / "test_cases/sample-1"
        (self.case_dir / "description").mkdir(parents=True)
        self.source = self.case_dir / "fixed/contracts/Vault.sol"
        self.source.parent.mkdir(parents=True)
        self.source.write_text("contract Vault {}\n", encoding="utf-8")
        self.row = {"case_id": "sample-1", "directory": "datasets/test_cases/sample-1"}
        self.fixed = {
            "schema_version": 2,
            "status": "verified",
            "case_id": "sample-1",
            "references": [{"url": "https://github.com/example/vault/commit/" + "a" * 40, "title": "修复提交"}],
            "versions": [{"repository": "https://github.com/example/vault", "commit": "a" * 40}],
            "files": [{
                "path": "../fixed/contracts/Vault.sol",
                "upstream_path": "contracts/Vault.sol",
                "source_url": "https://github.com/example/vault/commit/" + "a" * 40 + "/Vault.sol",
                "sha256": wb.sha256(self.source),
                "line_count": 1,
            }],
        }

    def tearDown(self):
        wb.ROOT, wb.DATA = self.old
        self.temp.cleanup()

    def errors(self, fixed=None):
        return wb.fixed_versions.validate(
            wb.fixed_context(), self.row, {"fixed_version": fixed or self.fixed}, registered=False
        )

    def test_v2_source_only_record_reuses_commit_hash_and_path_checks(self):
        self.assertEqual(self.errors(), [])

    def test_v2_source_only_record_remains_valid_after_case_exclusion(self):
        excluded = self.data / "excluded_cases/sample-1"
        excluded.parent.mkdir(parents=True)
        self.case_dir.rename(excluded)
        self.case_dir = excluded
        self.source = excluded / "fixed/contracts/Vault.sol"
        self.row["directory"] = "datasets/excluded_cases/sample-1"
        self.fixed["files"][0]["sha256"] = wb.sha256(self.source)
        self.assertEqual(self.errors(), [])

    def test_v2_rejects_review_notes_at_top_level(self):
        record = {**self.fixed, "summary": "审核判断"}
        self.assertTrue(any("禁止非来源字段" in error for error in self.errors(record)))

    def test_v2_rejects_non_source_fields_in_file_and_reference(self):
        record = {**self.fixed}
        record["files"] = [{**self.fixed["files"][0], "review_note": "思考过程"}]
        record["references"] = [{**self.fixed["references"][0], "supports": "判断依据"}]
        errors = self.errors(record)
        self.assertTrue(any("文件只允许来源身份字段" in error for error in errors))
        self.assertTrue(any("引用只允许 url/title" in error for error in errors))

    def test_v2_accepts_declared_provenance_enums_and_rejects_other_values(self):
        record = {**self.fixed}
        record["versions"] = [{**self.fixed["versions"][0], "source_relationship": "reference_dependency"}]
        record["files"] = [{**self.fixed["files"][0], "byte_transform": "append_trailing_lf"}]
        self.assertEqual(self.errors(record), [])
        record["files"] = [{**record["files"][0], "byte_transform": "manual_edit"}]
        self.assertTrue(any("byte_transform 只能为 append_trailing_lf" in error for error in self.errors(record)))

    def test_v2_closes_nested_source_identity_objects(self):
        record = {**self.fixed}
        record["files"] = [{**self.fixed["files"][0], "source_version": {
            "chain": 1, "address": "0x" + "b" * 40, "block_number": 7, "reason": "review note",
        }}]
        self.assertTrue(any("source_version 含有非来源身份字段" in error for error in self.errors(record)))

    def test_v2_keeps_file_to_registered_commit_binding(self):
        record = {**self.fixed}
        record["files"] = [{
            **self.fixed["files"][0],
            "source_url": "https://github.com/example/vault/blob/main/Vault.sol",
        }]
        self.assertTrue(any("未锁定已登记 commit" in error for error in self.errors(record)))

    def test_v2_render_contains_only_source_information(self):
        rendered = wb.fixed_versions.render(self.fixed)
        self.assertIn("修复代码来源", rendered)
        self.assertIn("SHA-256", rendered)
        self.assertIn("修复提交", rendered)
        self.assertNotIn("调研记录", rendered)
        self.assertNotIn("核验与范围", rendered)
        self.assertNotIn("判断依据", rendered)


if __name__ == "__main__":
    unittest.main()
