import hashlib
import base64
import importlib.util
import json
import re
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "workbench.py"
SPEC = importlib.util.spec_from_file_location("dataset_workbench", MODULE_PATH)
wb = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(wb)


class DatasetWorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.data = self.root / "datasets"
        self.site = self.root / "misc/dataset-workbench"
        self.workbench = self.site / "workbench.py"
        self.workbench.parent.mkdir(parents=True)
        self.workbench.write_text("", encoding="utf-8")
        self.old = (wb.ROOT, wb.DATA, wb.WORKBENCH, wb.DIST, wb.SNAPSHOTS)
        wb.ROOT = self.root
        wb.DATA = self.data
        wb.WORKBENCH = self.site
        wb.DIST = self.site / "dist"
        wb.SNAPSHOTS = self.site / "snapshots"
        self.write_case("sample-1", "classified")
        wb.write_json(self.data / "ac_categories.json", {
            "Authorization Enforcement Gap": {
                "id": "authorization-enforcement-gap",
                "label": "Authorization Enforcement Gap",
                "description": "约束未在入口执行。",
                "cases": {"sample-1": {"summary": "案例摘要。"}},
            }
        })
        wb.write_json(self.data / "manifest.json", {
            "schema_version": 2,
            "registry_version": 1,
            "counts": {"by_status": {"classified": 1, "excluded": 0}, "test_cases": 1, "excluded_cases": 0, "total": 1},
            "selection_policy": {"default_status": "classified", "default_count": 1, "excluded_count": 0},
            "cases": [self.manifest_row("sample-1", "classified", ["authorization-enforcement-gap"])],
        })

    def tearDown(self):
        wb.ROOT, wb.DATA, wb.WORKBENCH, wb.DIST, wb.SNAPSHOTS = self.old
        self.temp.cleanup()

    def write_case(self, case_id, status):
        parent = "test_cases" if status == "classified" else "excluded_cases"
        case_dir = self.data / parent / case_id
        description = case_dir / "description"
        (case_dir / "buggy").mkdir(parents=True, exist_ok=True)
        (description / "assets").mkdir(parents=True, exist_ok=True)
        (case_dir / "buggy/Vault.sol").write_text("contract Vault {\n  function withdraw() external {}\n}\n", encoding="utf-8")
        (description / "assets/diagram.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'></svg>", encoding="utf-8")
        metadata = {
            "case_id": case_id,
            "title": "Vault withdraw check",
            "project": "Vault",
            "dataset": "Code4rena",
            "audit": "contest-v1",
            "severity": "M",
            "source_url": "https://example.test/report",
            "sources": [{"path": "../buggy/Vault.sol", "sha256": wb.sha256(case_dir / "buggy/Vault.sol")}],
            "source_records": [{"finding": "M-01"}],
        }
        wb.write_json(description / "case.json", metadata)
        html = f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><body><article id="case" data-case-id="{case_id}" data-status="{status}" data-source-records='[]'>
<section data-record-type="description"><p data-field="paragraph">Details with <code>withdraw</code>.</p></section>
<img src="assets/diagram.svg" alt="diagram"><section data-record-type="snippet" data-source-file="Vault.sol" data-provenance="dataset"><a data-field="source-link" href="../buggy/Vault.sol#L2">source</a><ol data-field="line-range" data-start="1" data-end="3"><li data-line="2">function withdraw() external {{}}</li></ol><aside data-record-type="snippet-note" data-from="2"><p data-field="text">permission check</p></aside></section>
<section data-record-type="classification" data-status="{status}" data-pattern-ids='["authorization-enforcement-gap"]'><p data-field="summary">Case summary</p><p data-field="reason">Reason</p><ul data-field="pattern-summaries"><li data-pattern-id="authorization-enforcement-gap"></li></ul></section>
<details data-record-type="confirmation" data-date="2026-01-01" data-basis="old-review" data-classification="classified" data-legacy-json='{{"date":"2026-01-01","basis":"old-review","classification":"classified","mechanism":"Old mechanism","reason":"Old confirmation reason","scope":"Old scope","fixCommit":"abc123"}}'><summary>确认记录</summary><div data-field="confirmation" data-legacy-json='{{"date":"2026-01-01","basis":"old-review","classification":"classified","mechanism":"Old mechanism","reason":"Old confirmation reason","scope":"Old scope","fixCommit":"abc123"}}'><div data-key="date"><strong>date</strong><span data-field="confirmation" data-legacy-json='"2026-01-01"'>2026-01-01</span></div><div data-key="classification"><strong>classification</strong><span data-field="confirmation" data-legacy-json='"classified"'>classified</span></div><div data-key="reason"><strong>reason</strong><span data-field="confirmation" data-legacy-json='"Old confirmation reason"'>Old confirmation reason</span></div><div data-key="mechanism"><strong>mechanism</strong><span data-field="confirmation" data-legacy-json='"Old mechanism"'>Old mechanism</span></div><div data-key="scope"><strong>scope</strong><span data-field="confirmation" data-legacy-json='"Old scope"'>Old scope</span></div></div></details>
</article></body></html>'''
        (description / "index.html").write_text(html, encoding="utf-8")
        return case_dir

    def manifest_row(self, case_id, status, pattern_ids):
        case_dir = self.data / ("test_cases" if status == "classified" else "excluded_cases") / case_id
        case_json = case_dir / "description/case.json"
        detail = case_dir / "description/index.html"
        if not case_json.exists():
            self.write_case(case_id, status)
        return {
            "case_id": case_id,
            "metadata_path": case_json.relative_to(self.root).as_posix(),
            "detail_path": detail.relative_to(self.root).as_posix(),
            "detail_ref": detail.relative_to(self.root).as_posix(),
            "status": status,
            "pattern_ids": pattern_ids,
            "ground_truth": {"summary": "Case summary", "reason": "Reason"},
            "source_files": [{
                "path": (case_dir / "buggy/Vault.sol").relative_to(self.root).as_posix(),
                "sha256": wb.sha256(case_dir / "buggy/Vault.sol"),
                "line_count": 3,
                "reviewed_snippets": [{
                    "start": 2,
                    "end": 2,
                    "source_path": (case_dir / "buggy/Vault.sol").relative_to(self.root).as_posix(),
                }],
            }],
            "reviewed_snippets": [{
                "start": 2,
                "end": 2,
                "source_path": (case_dir / "buggy/Vault.sol").relative_to(self.root).as_posix(),
            }],
            "snippets": [{
                "start": 2,
                "end": 2,
                "source_path": (case_dir / "buggy/Vault.sol").relative_to(self.root).as_posix(),
            }],
            "assets": [{
                "path": (case_dir / "description/assets/diagram.svg").relative_to(self.root).as_posix(),
                "sha256": wb.sha256(case_dir / "description/assets/diagram.svg"),
                "bytes": (case_dir / "description/assets/diagram.svg").stat().st_size,
                "source_origin": "curated-evidence",
                "role": "illustration",
            }],
            "snippets": [{
                "start": 2,
                "end": 2,
                "source_path": (case_dir / "buggy/Vault.sol").relative_to(self.root).as_posix(),
            }],
            "metadata_sha256": wb.sha256(case_json),
            "detail_sha256": wb.sha256(detail),
        }

    def test_validate_and_build_preserve_case_resources_and_relative_source_links(self):
        self.assertEqual(wb.validate_dataset(), [])
        out = wb.build_site()
        detail_copy = out / "cases/sample-1/description/index.html"
        source_copy = out / "cases/sample-1/buggy/Vault.sol"
        image_copy = out / "cases/sample-1/description/assets/diagram.svg"
        page = (out / "cases/sample-1.html").read_text(encoding="utf-8")
        self.assertIn('href="../cases/sample-1/description/index.html"', page)
        self.assertNotIn('<iframe', page)
        self.assertTrue((out / 'assets/data.js').is_file())
        self.assertTrue((out / 'assets/style.css').is_file())
        self.assertTrue((out / 'entries.html').is_file())
        self.assertIn('href="../buggy/Vault.sol#L2"', detail_copy.read_text(encoding="utf-8"))
        self.assertTrue(source_copy.is_file())
        self.assertTrue(image_copy.is_file())
        self.assertTrue((out / "patterns/authorization-enforcement-gap.html").is_file())
        self.assertTrue((out / "excluded.html").is_file())

    def test_update_moves_case_and_archives_prior_category_and_manifest(self):
        source_before = (self.data / "test_cases/sample-1/buggy/Vault.sol").read_bytes()
        case_json_before = (self.data / "test_cases/sample-1/description/case.json").read_bytes()
        source_records_path = self.data / "test_cases/sample-1/description/assets/source-records.json"
        wb.write_json(source_records_path, {
            "sources": [{
                "path": "../buggy/Vault.sol",
                "reviewed_snippets": [{
                    "start": 2,
                    "end": 2,
                    "source_path": "datasets/test_cases/sample-1/buggy/Vault.sol",
                }],
            }],
        })
        manifest = wb.read_json(self.data / "manifest.json")
        manifest["cases"][0]["assets"].append({
            "path": "datasets/test_cases/sample-1/description/assets/source-records.json",
            "sha256": wb.sha256(source_records_path),
            "bytes": source_records_path.stat().st_size,
        })
        wb.write_json(self.data / "manifest.json", manifest)
        wb.update_case("sample-1", "excluded", [], "", "边界不属于本数据集。", "用户复核决定排除。")
        moved = self.data / "excluded_cases/sample-1"
        detail = moved / "description/index.html"
        self.assertTrue(detail.is_file())
        self.assertFalse((self.data / "test_cases/sample-1").exists())
        self.assertEqual((moved / "buggy/Vault.sol").read_bytes(), source_before)
        self.assertEqual((moved / "description/case.json").read_bytes(), case_json_before)
        self.assertIn('href="../buggy/Vault.sol#L2"', detail.read_text(encoding="utf-8"))
        self.assertEqual(wb.read_json(moved / "description/case.json")["sources"][0]["path"], "../buggy/Vault.sol")
        updated, categories, rows = wb.load_state()
        self.assertEqual(updated["registry_version"], 2)
        self.assertEqual(rows["sample-1"]["status"], "excluded")
        self.assertEqual(rows["sample-1"]["source_files"][0]["path"], "datasets/excluded_cases/sample-1/buggy/Vault.sol")
        self.assertIsInstance(rows["sample-1"]["ground_truth"], dict)
        self.assertEqual(rows["sample-1"]["ground_truth"]["reason"], "边界不属于本数据集。")
        self.assertEqual(rows["sample-1"]["ground_truth"]["summary"], "Case summary")
        self.assertEqual(updated["counts"], {"by_status": {"classified": 0, "excluded": 1}, "test_cases": 0, "excluded_cases": 1, "total": 1})
        self.assertEqual(updated["selection_policy"]["default_count"], 0)
        self.assertEqual(updated["selection_policy"]["excluded_count"], 1)
        self.assertNotIn("sample-1", categories["Authorization Enforcement Gap"]["cases"])
        self.assertTrue((wb.SNAPSHOTS / "manifest.v1.json").is_file())
        self.assertTrue((wb.SNAPSHOTS / "ac_categories.v1.json").is_file())
        updated_html = (self.data / "excluded_cases/sample-1/description/index.html").read_text(encoding="utf-8")
        self.assertIn('data-status="excluded"', updated_html)
        self.assertIn('<article id="case" data-case-id="sample-1" data-status="excluded"', updated_html)
        self.assertIn("用户复核决定排除。", updated_html)
        self.assertIn('<p data-field="summary">Case summary</p>', updated_html)
        self.assertIn('data-classification="excluded"', updated_html)
        self.assertIn("边界不属于本数据集。", updated_html)
        self.assertIn("data-record-type=\"review-event\"", updated_html)
        self.assertIn("Old confirmation reason", updated_html)
        confirmation_match = wb.confirmation_block(updated_html)
        self.assertIsNotNone(confirmation_match)
        confirmation_tag = confirmation_match.group(0).split(">", 1)[0] + ">"
        confirmation = json.loads(wb.tag_attribute(confirmation_tag, "data-legacy-json"))
        self.assertEqual(confirmation["classification"], "excluded")
        self.assertEqual(confirmation["reason"], "边界不属于本数据集。")
        event_match = re.search(r"<details\b(?=[^>]*data-record-type=[\"']review-event[\"'])[^>]*>", updated_html)
        event = json.loads(wb.tag_attribute(event_match.group(0), "data-legacy-json"))
        self.assertEqual(event["before"]["confirmation"]["reason"], "Old confirmation reason")
        self.assertEqual(rows["sample-1"]["snippets"][0]["source_path"], "datasets/excluded_cases/sample-1/buggy/Vault.sol")
        self.assertEqual(rows["sample-1"]["reviewed_snippets"][0]["source_path"], "datasets/excluded_cases/sample-1/buggy/Vault.sol")
        self.assertEqual(rows["sample-1"]["source_files"][0]["reviewed_snippets"][0]["source_path"], "datasets/excluded_cases/sample-1/buggy/Vault.sol")
        moved_source_records = wb.read_json(moved / "description/assets/source-records.json")
        self.assertEqual(
            moved_source_records["sources"][0]["reviewed_snippets"][0]["source_path"],
            "datasets/excluded_cases/sample-1/buggy/Vault.sol",
        )
        moved_source_records_asset = next(
            asset for asset in rows["sample-1"]["assets"] if asset["path"].endswith("source-records.json")
        )
        self.assertEqual(moved_source_records_asset["sha256"], wb.sha256(moved / "description/assets/source-records.json"))
        self.assertEqual(moved_source_records_asset["bytes"], (moved / "description/assets/source-records.json").stat().st_size)
        self.assertEqual(wb.validate_dataset(), [])

        history_count = updated_html.count('data-record-type="review-history"')
        wb.update_case("sample-1", "excluded", [], "", "边界不属于本数据集。", "用户复核决定排除。")
        repeated, _, _ = wb.load_state()
        self.assertEqual(repeated["registry_version"], 2)
        self.assertEqual(sorted(p.name for p in wb.SNAPSHOTS.iterdir()), ["ac_categories.v1.json", "manifest.v1.json"])
        self.assertEqual(detail.read_text(encoding="utf-8").count('data-record-type="review-history"'), history_count)
        self.assertEqual((moved / "buggy/Vault.sol").read_bytes(), source_before)
        self.assertEqual(wb.validate_dataset(), [])

    def test_refresh_evaluation_reference_counts_tracks_only_classified_cases(self):
        manifest = wb.read_json(self.data / "manifest.json")
        manifest["evaluation_references"] = {
            "schema_version": 1,
            "cases": 2,
            "findings": 3,
            "by_review_status": {"human_reviewed": 1, "source_checked": 2},
            "authoring_run": "frozen-run",
            "historical_denominators_changed": False,
        }
        manifest["cases"][0]["evaluation_reference"] = {
            "finding_count": 2,
            "review_statuses": {"source_checked": 2},
        }
        wb.refresh_evaluation_reference_counts(manifest)
        self.assertEqual(manifest["evaluation_references"]["cases"], 1)
        self.assertEqual(manifest["evaluation_references"]["findings"], 2)
        self.assertEqual(manifest["evaluation_references"]["by_review_status"], {"source_checked": 2})
        self.assertEqual(manifest["evaluation_references"]["authoring_run"], "frozen-run")

        manifest["cases"][0]["status"] = "excluded"
        wb.refresh_evaluation_reference_counts(manifest)
        self.assertEqual(manifest["evaluation_references"]["cases"], 0)
        self.assertEqual(manifest["evaluation_references"]["findings"], 0)
        self.assertEqual(manifest["evaluation_references"]["by_review_status"], {})

    def test_update_field_adds_reason_to_legacy_classification_section(self):
        section = (
            '<section data-record-type="classification">'
            '<div data-field="summary"><p>Legacy summary</p></div>'
            '<div data-record-type="pattern-summary" data-pattern-id="sample"><p>Pattern</p></div>'
            '</section>'
        )
        updated = wb.update_field(section, "reason", "按当前研究边界排除。")
        self.assertEqual(wb.field_value(updated, "reason"), "按当前研究边界排除。")
        self.assertLess(updated.index('data-field="reason"'), updated.index('data-record-type="pattern-summary"'))

    def test_update_rolls_back_when_post_write_validation_fails(self):
        manifest_before = (self.data / "manifest.json").read_bytes()
        categories_before = (self.data / "ac_categories.json").read_bytes()
        html_before = (self.data / "test_cases/sample-1/description/index.html").read_bytes()
        with patch.object(wb, "validate_dataset", side_effect=[[], ["synthetic post-write error"]]):
            with self.assertRaisesRegex(wb.WorkbenchError, "已回滚"):
                wb.update_case("sample-1", "excluded", [], "", "排除原因。", "用户复核决定排除。")
        self.assertTrue((self.data / "test_cases/sample-1").is_dir())
        self.assertFalse((self.data / "excluded_cases/sample-1").exists())
        self.assertEqual((self.data / "manifest.json").read_bytes(), manifest_before)
        self.assertEqual((self.data / "ac_categories.json").read_bytes(), categories_before)
        self.assertEqual((self.data / "test_cases/sample-1/description/index.html").read_bytes(), html_before)
        self.assertFalse(wb.SNAPSHOTS.exists())

    def test_update_preserves_and_edits_per_category_summaries_and_normalizes_legacy_csv(self):
        categories = wb.read_json(self.data / "ac_categories.json")
        categories["Second Pattern"] = {
            "id": "second-pattern", "label": "Second Pattern", "description": "Another pattern.",
            "cases": {"sample-1": {"summary": "Old second summary"}},
        }
        categories["Authorization Enforcement Gap"]["cases"]["sample-1"]["summary"] = "Old first summary"
        wb.write_json(self.data / "ac_categories.json", categories)
        manifest = wb.read_json(self.data / "manifest.json")
        row = manifest["cases"][0]
        row["pattern_ids"] = ["authorization-enforcement-gap", "second-pattern"]
        wb.write_json(self.data / "manifest.json", manifest)
        detail = self.data / "test_cases/sample-1/description/index.html"
        source = detail.read_text(encoding="utf-8")
        source = source.replace("data-pattern-ids='[\"authorization-enforcement-gap\"]'", 'data-pattern-ids="authorization-enforcement-gap,second-pattern"')
        source = source.replace(
            '<p data-field="summary">Case summary</p><p data-field="reason">Reason</p><ul data-field="pattern-summaries"><li data-pattern-id="authorization-enforcement-gap"></li></ul>',
            '<div data-field="summary" data-legacy-json="&quot;Case summary&quot;"><h3>Summary</h3><p>Case summary</p></div>'
            '<div data-field="reason" data-legacy-json="&quot;Reason&quot;"><h3>Reason</h3><p>Reason</p></div>'
            '<div data-record-type="pattern-summary" data-pattern-id="authorization-enforcement-gap" data-legacy-json="&quot;Old first summary&quot;"><h3>Authorization Enforcement Gap</h3><p>Old first summary</p></div>'
            '<div data-record-type="pattern-summary" data-pattern-id="second-pattern" data-legacy-json="&quot;Old second summary&quot;"><h3>Second Pattern</h3><p>Old second summary</p></div>',
        )
        detail.write_text(source, encoding="utf-8")
        row["detail_sha256"] = wb.sha256(detail)
        wb.write_json(self.data / "manifest.json", manifest)

        wb.update_case(
            "sample-1", "classified", ["authorization-enforcement-gap", "second-pattern"],
            "Updated common summary", "Updated reason", "Reviewed with two labels.",
            {"second-pattern": "Edited second summary"},
        )
        updated, updated_categories, rows = wb.load_state()
        updated_html = detail.read_text(encoding="utf-8")
        self.assertIn('data-pattern-ids="[&quot;authorization-enforcement-gap&quot;,&quot;second-pattern&quot;]"', updated_html)
        self.assertIn("Old first summary", updated_html)
        self.assertIn("Edited second summary", updated_html)
        self.assertNotIn("Old second summary</p>", updated_html)
        self.assertEqual(updated_categories["Authorization Enforcement Gap"]["cases"]["sample-1"]["summary"], "Old first summary")
        self.assertEqual(updated_categories["Second Pattern"]["cases"]["sample-1"]["summary"], "Edited second summary")
        current, notes = wb.current_classification(detail)
        self.assertEqual(current["pattern_ids"], ["authorization-enforcement-gap", "second-pattern"])
        self.assertEqual(current["pattern_summaries"], {"authorization-enforcement-gap": "Old first summary", "second-pattern": "Edited second summary"})
        self.assertEqual(current["summary"], "Updated common summary")
        self.assertEqual(current["reason"], "Updated reason")
        self.assertIn("Reviewed with two labels.", notes)
        history_count = updated_html.count('data-record-type="review-history"')
        wb.update_case(
            "sample-1", "classified", ["authorization-enforcement-gap", "second-pattern"],
            "Updated common summary", "Updated reason", "Reviewed with two labels.",
            {"second-pattern": "Edited second summary"},
        )
        repeated, _, _ = wb.load_state()
        self.assertEqual(repeated["registry_version"], updated["registry_version"])
        self.assertEqual(detail.read_text(encoding="utf-8").count('data-record-type="review-history"'), history_count)

    def test_update_can_atomically_refresh_case_narrative_and_remains_idempotent(self):
        detail = self.data / "test_cases/sample-1/description/index.html"
        source = detail.read_text(encoding="utf-8").replace(
            '<section data-record-type="description"><p data-field="paragraph">Details with <code>withdraw</code>.</p></section>',
            '<p data-field="shortDescription" data-legacy-json="&quot;Old short&quot;">Old short</p>'
            '<section data-record-type="description" data-field="description"><h2>Description</h2>'
            '<div data-field="description" data-legacy-json="[&quot;Old description&quot;]"><ul>'
            '<li><span data-field="description" data-legacy-json="&quot;Old description&quot;">Old description</span></li>'
            '</ul></div></section>'
            '<section data-record-type="steps" data-field="steps"><h2>Steps</h2>'
            '<div data-field="steps" data-legacy-json="[&quot;Old step&quot;]"><ol>'
            '<li><span data-field="steps" data-legacy-json="&quot;Old step&quot;">Old step</span></li>'
            '</ol></div></section>'
            '<section data-record-type="fix" data-field="fix"><h2>Fix</h2>'
            '<div data-field="fix" data-legacy-json="[&quot;Old fix&quot;]"><ul>'
            '<li><span data-field="fix" data-legacy-json="&quot;Old fix&quot;">Old fix</span></li>'
            '</ul></div></section>',
        )
        detail.write_text(source, encoding="utf-8")
        manifest = wb.read_json(self.data / "manifest.json")
        manifest["cases"][0]["detail_sha256"] = wb.sha256(detail)
        wb.write_json(self.data / "manifest.json", manifest)

        args = (
            "sample-1", "classified", ["authorization-enforcement-gap"],
            "Updated summary", "Updated reason", "Narrative reviewed.", {},
            "Use `Router.removeLiquidity()`.",
            ["Only `Pools.removeLiquidity()` lacks the caller check."],
            ["Call `Pools.removeLiquidity()` directly."],
            ["Add `onlyRouter`."],
        )
        wb.update_case(*args)
        updated = detail.read_text(encoding="utf-8")
        self.assertIn("Use <code>Router.removeLiquidity()</code>.", updated)
        self.assertIn("Only <code>Pools.removeLiquidity()</code> lacks the caller check.", updated)
        self.assertIn('data-legacy-json="&quot;Add `onlyRouter`.&quot;"', updated)
        version = wb.read_json(self.data / "manifest.json")["registry_version"]
        history_count = updated.count('data-record-type="review-event"')

        wb.update_case(*args)
        self.assertEqual(wb.read_json(self.data / "manifest.json")["registry_version"], version)
        self.assertEqual(detail.read_text(encoding="utf-8").count('data-record-type="review-event"'), history_count)

    def test_update_rolls_back_all_files_and_snapshots_on_late_write_failure(self):
        manifest_before = (self.data / "manifest.json").read_bytes()
        categories_before = (self.data / "ac_categories.json").read_bytes()
        html_path = self.data / "test_cases/sample-1/description/index.html"
        html_before = html_path.read_bytes()
        source_before = (self.data / "test_cases/sample-1/buggy/Vault.sol").read_bytes()
        original_atomic_write = wb.atomic_write
        failed = False

        def fail_once_on_manifest(path, data):
            nonlocal failed
            if path == self.data / "manifest.json" and not failed:
                failed = True
                raise OSError("simulated manifest write failure")
            return original_atomic_write(path, data)

        with patch.object(wb, "atomic_write", side_effect=fail_once_on_manifest):
            with self.assertRaises(wb.WorkbenchError):
                wb.update_case("sample-1", "excluded", [], "", "Removal reason", "Review note")

        self.assertTrue(failed)
        self.assertTrue((self.data / "test_cases/sample-1").is_dir())
        self.assertFalse((self.data / "excluded_cases/sample-1").exists())
        self.assertEqual((self.data / "manifest.json").read_bytes(), manifest_before)
        self.assertEqual((self.data / "ac_categories.json").read_bytes(), categories_before)
        self.assertEqual(html_path.read_bytes(), html_before)
        self.assertEqual((self.data / "test_cases/sample-1/buggy/Vault.sol").read_bytes(), source_before)
        self.assertEqual(list(wb.SNAPSHOTS.glob("*.json")) if wb.SNAPSHOTS.exists() else [], [])

    def test_validation_rejects_classified_case_without_category(self):
        categories = wb.read_json(self.data / "ac_categories.json")
        categories["Authorization Enforcement Gap"]["cases"] = {}
        wb.write_json(self.data / "ac_categories.json", categories)
        self.assertTrue(any("未归入任何类别" in error for error in wb.validate_dataset()))

    def test_validation_rejects_changed_detail_hash(self):
        detail = self.data / "test_cases/sample-1/description/index.html"
        detail.write_text(detail.read_text(encoding="utf-8") + "<!-- changed -->", encoding="utf-8")
        self.assertTrue(any("detail_sha256 mismatch" in e for e in wb.validate_dataset()))

    def test_validation_rejects_changed_manifest_asset(self):
        asset = self.data / "test_cases/sample-1/description/assets/diagram.svg"
        asset.write_text("<svg>changed</svg>", encoding="utf-8")
        self.assertTrue(any("asset sha256 mismatch" in e for e in wb.validate_dataset()))

    def test_validation_rejects_stale_registered_source_path(self):
        manifest = wb.read_json(self.data / "manifest.json")
        manifest["cases"][0]["reviewed_snippets"][0]["source_path"] = (
            "datasets/excluded_cases/sample-1/buggy/Vault.sol"
        )
        wb.write_json(self.data / "manifest.json", manifest)
        self.assertTrue(any("manifest source_path" in e for e in wb.validate_dataset()))

    def add_fixed_record(self, status="verified"):
        case_dir = self.data / "test_cases/sample-1"
        fixed_path = case_dir / "fixed/contracts/Vault.sol"
        fixed_path.parent.mkdir(parents=True, exist_ok=True)
        fixed_path.write_text("contract Vault { function withdraw() external onlyOwner {} }\n")
        record = {
            "schema_version": 1, "status": status, "checked_at": "2026-10-29",
            "case_id": "sample-1", "finding": "M-01", "summary": "入口补充所有者检查。",
            "sources_reviewed": 1,
            "search_log": [{"query": "fix", "url": "https://example.test/report", "outcome": "查阅修复提交"}],
            "references": [{"url": "https://example.test/report", "title": "报告", "supports": "对应 finding"}],
            "versions": [{"repository": "https://github.com/example/vault", "commit": "a" * 40}],
            "files": [{"path": "../fixed/contracts/Vault.sol", "upstream_path": "contracts/Vault.sol", "source_url": "https://example.test/" + "a" * 40 + "/Vault.sol", "sha256": wb.sha256(fixed_path), "line_count": 1}],
            "verification": {"method": "比对入口检查", "results": ["增加 onlyOwner"], "limitations": ["未检查其他问题"]},
        }
        path = case_dir / "description/case.json"
        metadata = wb.read_json(path)
        metadata["fixed_version"] = record
        wb.write_json(path, metadata)
        return path, fixed_path

    def add_test_admission(self):
        path, _ = self.add_fixed_record()
        metadata = wb.read_json(path)
        metadata["fixed_version"]["authorization_review"] = {
            "tn_eligibility": "eligible_with_assumptions",
            "assumptions": ["治理角色配置可信。", "部署时已完成原子初始化。"],
        }
        metadata["fixed_version"]["test_admission"] = {
            "included": True,
            "expected_label": "TN",
            "decision_by": "user",
            "decided_at": "2026-10-30",
        }
        wb.write_json(path, metadata)
        return path

    def test_fixed_test_admission_is_validated_and_rendered_with_assumptions(self):
        self.add_test_admission()
        self.assertEqual(wb.fixed_versions.sync(wb.fixed_context()), 1)
        rendered = (self.data / "test_cases/sample-1/description/index.html").read_text(encoding="utf-8")
        self.assertIn("已按用户决定纳入真阴性（TN）测试", rendered)
        self.assertIn("治理角色配置可信。", rendered)
        self.assertIn("部署时已完成原子初始化。", rendered)

    def test_fixed_test_admission_rejects_invalid_eligibility_status(self):
        path = self.add_test_admission()
        metadata = wb.read_json(path)
        metadata["fixed_version"]["authorization_review"]["tn_eligibility"] = "eligible"
        wb.write_json(path, metadata)
        with self.assertRaisesRegex(wb.WorkbenchError, "eligible_with_assumptions"):
            wb.fixed_versions.sync(wb.fixed_context())

    def test_fixed_test_admission_rejects_invalid_label_or_decision_marker(self):
        path = self.add_test_admission()
        metadata = wb.read_json(path)
        for field, value, message in (
            ("expected_label", "FP", "expected_label 必须为 TN"),
            ("decision_by", "agent", "decision_by 必须为 user"),
            ("included", False, "included 只能为 true"),
        ):
            with self.subTest(field=field):
                metadata["fixed_version"]["test_admission"][field] = value
                wb.write_json(path, metadata)
                with self.assertRaisesRegex(wb.WorkbenchError, message):
                    wb.fixed_versions.sync(wb.fixed_context())
                metadata["fixed_version"]["test_admission"][field] = {
                    "expected_label": "TN", "decision_by": "user", "included": True
                }[field]

    def test_fixed_test_admission_rejects_unverified_fixed_version(self):
        path = self.add_test_admission()
        metadata = wb.read_json(path)
        metadata["fixed_version"]["status"] = "candidate_unverified"
        wb.write_json(path, metadata)
        with self.assertRaisesRegex(wb.WorkbenchError, "未核验状态不能登记 fixed 文件"):
            wb.fixed_versions.sync(wb.fixed_context())

    def add_chain_fixed_file(self, metadata_path):
        case_dir = self.data / "test_cases/sample-1"
        fixed_path = case_dir / "fixed/contracts/Bank.sol"
        fixed_path.write_text("contract Bank { function withdraw() external onlyOwner {} }\n", encoding="utf-8")
        metadata = wb.read_json(metadata_path)
        fixed = metadata["fixed_version"]
        chain_version = {"chain": 56, "address": "0x" + "b" * 40, "block_number": 18448168}
        fixed["versions"].append({**chain_version, "source": "Sourcify"})
        fixed["files"].append({
            "path": "../fixed/contracts/Bank.sol",
            "upstream_path": "contracts/Bank.sol",
            "source_url": f"https://sourcify.dev/server/v2/contract/{chain_version['chain']}/{chain_version['address']}?fields=sources",
            "source_version": chain_version,
            "sha256": wb.sha256(fixed_path),
            "line_count": 1,
        })
        wb.write_json(metadata_path, metadata)
        return fixed_path, chain_version

    def add_package_fixed_file(self, metadata_path):
        case_dir = self.data / "test_cases/sample-1"
        source = case_dir / "fixed/contracts/Package.sol"
        source.write_text("library Package {}\n", encoding="utf-8")
        metadata = wb.read_json(metadata_path)
        fixed = metadata["fixed_version"]
        package = {
            "package": "@example/utils", "version": "2.2.10",
            "resolved_url": "https://registry.npmjs.org/@example/utils/-/utils-2.2.10.tgz",
            "sha1": "b" * 40,
            "integrity": "sha512-" + base64.b64encode(bytes(64)).decode(),
        }
        fixed["versions"].append(dict(package))
        fixed["files"].append({
            "path": "../fixed/contracts/Package.sol", "upstream_path": "contracts/Package.sol",
            "source_url": package["resolved_url"], "source_package": dict(package),
            "sha256": wb.sha256(source), "line_count": 1,
        })
        wb.write_json(metadata_path, metadata)
        return package

    def externalize_case_metadata(self, case_dir):
        metadata_path = case_dir / "description/case.json"
        metadata = wb.read_json(metadata_path)
        compact, files = wb.case_metadata.split_metadata(metadata)
        manifest_path = self.data / "manifest.json"
        manifest = wb.read_json(manifest_path)
        row = wb.case_manifest(manifest)[metadata["case_id"]]
        for relative, content in files.items():
            target = case_dir / "description" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        wb.case_metadata.register_details(row, case_dir, self.root, files)
        wb.write_json(metadata_path, compact)
        row["metadata_sha256"] = wb.sha256(metadata_path)
        wb.write_json(manifest_path, manifest)

    def add_fixed_context(self, relative="context/source-context.json", content='{"schema_version":1}\n'):
        case_dir = self.data / "test_cases/sample-1"
        path = case_dir / "description/assets/fixed" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_fixed_sync_keeps_buggy_inputs_and_classification_unchanged(self):
        before = wb.read_json(self.data / "manifest.json")["cases"][0]
        categories_before = (self.data / "ac_categories.json").read_bytes()
        self.add_fixed_record()
        self.assertEqual(wb.fixed_versions.sync(wb.fixed_context()), 1)
        after = wb.read_json(self.data / "manifest.json")["cases"][0]
        self.assertEqual(before["source_files"], after["source_files"])
        self.assertEqual(before["pattern_ids"], after["pattern_ids"])
        self.assertEqual(categories_before, (self.data / "ac_categories.json").read_bytes())
        self.assertEqual(len(after["fixed_source_files"]), 1)
        metadata_after = wb.read_json(self.data / "test_cases/sample-1/description/case.json")
        self.assertNotIn("metadata_schema_version", metadata_after)
        self.assertIsInstance(metadata_after["fixed_version"], dict)
        self.assertEqual(metadata_after["fixed_version"]["summary"], "入口补充所有者检查。")
        self.assertFalse((self.data / "test_cases/sample-1/description/assets/fixed-version.json").exists())
        self.assertEqual(wb.validate_dataset(), [])
        manifest_bytes = (self.data / "manifest.json").read_bytes()
        self.assertEqual(wb.fixed_versions.sync(wb.fixed_context()), 0)
        self.assertEqual(manifest_bytes, (self.data / "manifest.json").read_bytes())

    def test_fixed_rejects_unverified_files_and_changed_source(self):
        path, fixed_path = self.add_fixed_record("candidate_unverified")
        with self.assertRaisesRegex(wb.WorkbenchError, "未核验状态"):
            wb.fixed_versions.sync(wb.fixed_context())
        metadata = wb.read_json(path)
        metadata["fixed_version"]["status"] = "verified"
        wb.write_json(path, metadata)
        fixed_path.write_text("changed\n")
        with self.assertRaisesRegex(wb.WorkbenchError, "sha256 mismatch"):
            wb.fixed_versions.sync(wb.fixed_context())

    def test_fixed_sync_accepts_fixed_detail_edit_but_rejects_other_detail_tampering(self):
        self.add_fixed_record()
        case_dir = self.data / "test_cases/sample-1"
        self.externalize_case_metadata(case_dir)
        wb.fixed_versions.sync(wb.fixed_context())
        compact_path = case_dir / "description/case.json"
        compact = wb.read_json(compact_path)
        fixed_detail = case_dir / "description" / compact["fixed_version"]
        fixed = wb.read_json(fixed_detail)
        fixed["summary"] = "由详情文件直接更新的修复说明。"
        wb.write_json(fixed_detail, fixed)
        wb.fixed_versions.sync(wb.fixed_context())
        self.assertIn("由详情文件直接更新的修复说明。", (case_dir / "description/index.html").read_text(encoding="utf-8"))
        manifest_row = wb.case_manifest(wb.read_json(self.data / "manifest.json"))["sample-1"]
        source_records_asset = next(a for a in manifest_row["assets"] if a["path"].endswith("/assets/source-records.json"))
        tampered = self.root / source_records_asset["path"]
        tampered.write_text('{"tampered":true}\n', encoding="utf-8")
        with self.assertRaisesRegex(wb.WorkbenchError, "详情文件|SHA-256|bytes"):
            wb.fixed_versions.sync(wb.fixed_context())

    def test_fixed_sync_handles_compact_detail_and_renders_before_outer_article_close(self):
        self.add_fixed_record()
        case_dir = self.data / "test_cases/sample-1"
        self.externalize_case_metadata(case_dir)
        detail_path = case_dir / "description/index.html"
        detail_html = detail_path.read_text(encoding="utf-8").replace(
            '<section data-record-type="description">', '<article class="nested"><section data-record-type="description">'
        ).replace('</section>\n<img src="assets/diagram.svg"', '</section></article>\n<img src="assets/diagram.svg"', 1)
        detail_path.write_text(detail_html, encoding="utf-8")
        wb.fixed_versions.sync(wb.fixed_context())
        html = detail_path.read_text(encoding="utf-8")
        self.assertGreater(html.index('data-field="fixedVersion"'), html.index('</article>\n<img src="assets/diagram.svg"'))
        self.assertLess(html.index('data-field="fixedVersion"'), html.rfind("</article>"))
        compact = wb.read_json(case_dir / "description/case.json")
        self.assertEqual(compact["fixed_version"], "assets/fixed-version.json")
        row = wb.case_manifest(wb.read_json(self.data / "manifest.json"))["sample-1"]
        fixed_asset = next(asset for asset in row["assets"] if asset["path"].endswith("/assets/fixed-version.json"))
        fixed_detail = case_dir / "description/assets/fixed-version.json"
        self.assertEqual(fixed_asset["sha256"], wb.sha256(fixed_detail))

    def test_fixed_rejects_path_escape_and_mutable_version(self):
        path, _ = self.add_fixed_record()
        metadata = wb.read_json(path)
        metadata["fixed_version"]["versions"][0]["commit"] = "main"
        metadata["fixed_version"]["files"][0]["path"] = "../buggy/Vault.sol"
        wb.write_json(path, metadata)
        with self.assertRaisesRegex(wb.WorkbenchError, "完整 commit.*越出 fixed"):
            wb.fixed_versions.sync(wb.fixed_context())

    def test_fixed_sync_default_rejects_removed_registered_context(self):
        self.add_fixed_record()
        context = self.add_fixed_context()
        wb.fixed_versions.sync(wb.fixed_context())
        context.unlink()

        with self.assertRaisesRegex(wb.WorkbenchError, "asset 不存在"):
            wb.fixed_versions.sync(wb.fixed_context())

    def test_fixed_context_refresh_replaces_context_and_updates_manifest(self):
        self.add_fixed_record()
        old_context = self.add_fixed_context("context/source-context-old.json", '{"old":true}\n')
        wb.fixed_versions.sync(wb.fixed_context())
        old_context.unlink()
        new_context = self.add_fixed_context("context/source-context.json", '{"neutral":true}\n')

        self.assertEqual(wb.fixed_versions.sync(wb.fixed_context(), ["sample-1"], refresh_context=True), 1)
        row = wb.case_manifest(wb.read_json(self.data / "manifest.json"))["sample-1"]
        asset_paths = {asset["path"] for asset in row["assets"]}
        old_manifest_path = old_context.relative_to(self.root).as_posix()
        new_manifest_path = new_context.relative_to(self.root).as_posix()
        self.assertNotIn(old_manifest_path, asset_paths)
        new_asset = next(asset for asset in row["assets"] if asset["path"] == new_manifest_path)
        self.assertEqual(new_asset["sha256"], wb.sha256(new_context))
        self.assertEqual(len(row["fixed_source_files"]), 1)
        self.assertEqual(wb.validate_dataset(), [])

    def test_fixed_context_refresh_still_rejects_unrelated_asset_tampering(self):
        self.add_fixed_record()
        self.add_fixed_context()
        wb.fixed_versions.sync(wb.fixed_context())
        diagram = self.data / "test_cases/sample-1/description/assets/diagram.svg"
        diagram.write_text("<svg>tampered</svg>", encoding="utf-8")

        with self.assertRaisesRegex(wb.WorkbenchError, "asset sha256/bytes mismatch"):
            wb.fixed_versions.sync(wb.fixed_context(), ["sample-1"], refresh_context=True)

    def test_fixed_context_refresh_rejects_symlink(self):
        self.add_fixed_record()
        context_root = self.data / "test_cases/sample-1/description/assets/fixed/context"
        context_root.mkdir(parents=True, exist_ok=True)
        outside = self.root / "outside.json"
        outside.write_text('{"outside":true}\n', encoding="utf-8")
        try:
            (context_root / "linked.json").symlink_to(outside)
        except OSError as exc:
            self.skipTest(f"symlink unavailable: {exc}")

        with self.assertRaisesRegex(wb.WorkbenchError, "不允许符号链接"):
            wb.fixed_versions.sync(wb.fixed_context(), ["sample-1"], refresh_context=True)

    def test_sync_fixed_refresh_flag_requires_case(self):
        with patch.object(sys, "argv", ["workbench.py", "sync-fixed", "--refresh-context"]):
            with self.assertRaises(SystemExit) as raised:
                wb.main()
        self.assertEqual(raised.exception.code, 2)

    def test_fixed_sync_accepts_git_and_precisely_anchored_chain_sources_together(self):
        metadata_path, _ = self.add_fixed_record()
        self.add_chain_fixed_file(metadata_path)

        self.assertEqual(wb.fixed_versions.sync(wb.fixed_context()), 1)
        self.assertEqual(wb.validate_dataset(), [])
        row = wb.case_manifest(wb.read_json(self.data / "manifest.json"))["sample-1"]
        self.assertEqual(len(row["fixed_source_files"]), 2)

    def test_fixed_keeps_legacy_chain_only_source_without_source_version_valid(self):
        metadata_path, _ = self.add_fixed_record()
        metadata = wb.read_json(metadata_path)
        fixed = metadata["fixed_version"]
        chain_version = {"chain": 56, "address": "0x" + "b" * 40, "block_number": 18448168}
        fixed["versions"] = [{**chain_version, "source": "Sourcify"}]
        fixed["files"][0]["source_url"] = (
            f"https://sourcify.dev/server/v2/contract/{chain_version['chain']}/{chain_version['address']}?fields=sources"
        )
        fixed["files"][0].pop("source_version", None)
        wb.write_json(metadata_path, metadata)

        self.assertEqual(wb.fixed_versions.sync(wb.fixed_context()), 1)
        self.assertEqual(wb.validate_dataset(), [])

    def test_fixed_rejects_commit_only_in_query_string(self):
        metadata_path, _ = self.add_fixed_record()
        metadata = wb.read_json(metadata_path)
        metadata["fixed_version"]["files"][0]["source_url"] = (
            "https://example.test/Vault.sol?commit=" + "a" * 40
        )
        wb.write_json(metadata_path, metadata)

        with self.assertRaisesRegex(wb.WorkbenchError, "未锁定已登记 commit"):
            wb.fixed_versions.sync(wb.fixed_context())

    def test_fixed_rejects_unregistered_or_non_sourcify_chain_source(self):
        invalid_sources = [
            # Same address in an unrelated URL does not prove source identity.
            lambda version: f"https://example.test/{version['address']}",
            # URL chain must match the exact registered chain.
            lambda version: f"https://sourcify.dev/server/v2/contract/1/{version['address']}",
            # Query parameters cannot turn an arbitrary URL into a Sourcify source.
            lambda version: f"https://example.test/Vault.sol?commit={'a' * 40}&address={version['address']}",
            # A commit query does not anchor an otherwise valid chain endpoint.
            lambda version: f"https://sourcify.dev/server/v2/contract/{version['chain']}/{version['address']}?commit={'a' * 40}",
        ]
        for source_url in invalid_sources:
            with self.subTest(source_url=source_url):
                metadata_path, _ = self.add_fixed_record()
                _, version = self.add_chain_fixed_file(metadata_path)
                metadata = wb.read_json(metadata_path)
                metadata["fixed_version"]["files"][1]["source_url"] = source_url(version)
                wb.write_json(metadata_path, metadata)
                with self.assertRaisesRegex(wb.WorkbenchError, "链上来源 URL"):
                    wb.fixed_versions.sync(wb.fixed_context())

    def test_fixed_rejects_chain_version_with_wrong_block_or_unregistered_identity(self):
        for mutation in (
            lambda version: version.update(chain=1),
            lambda version: version.update(block_number=18448169),
            lambda version: version.update(address="0x" + "c" * 40),
        ):
            with self.subTest(mutation=mutation):
                metadata_path, _ = self.add_fixed_record()
                self.add_chain_fixed_file(metadata_path)
                metadata = wb.read_json(metadata_path)
                mutation(metadata["fixed_version"]["files"][1]["source_version"])
                wb.write_json(metadata_path, metadata)
                with self.assertRaisesRegex(wb.WorkbenchError, "未精确匹配已登记"):
                    wb.fixed_versions.sync(wb.fixed_context())

    def test_fixed_accepts_git_and_integrity_pinned_npm_context(self):
        metadata_path, _ = self.add_fixed_record()
        self.add_package_fixed_file(metadata_path)
        self.assertEqual(wb.fixed_versions.sync(wb.fixed_context()), 1)
        self.assertEqual(wb.validate_dataset(), [])
        fixed = wb.read_json(metadata_path)["fixed_version"]
        self.assertEqual(len(fixed["files"]), 2)

    def test_fixed_rejects_npm_source_with_changed_unregistered_identity(self):
        for mutation in (
            lambda value: value.update(version="2.2.11"),
            lambda value: value.update(sha1="c" * 40),
            lambda value: value.update(integrity="sha512-" + base64.b64encode(bytes([1]) * 64).decode()),
            lambda value: value.update(package="@example/other"),
        ):
            with self.subTest(mutation=mutation):
                metadata_path, _ = self.add_fixed_record()
                self.add_package_fixed_file(metadata_path)
                metadata = wb.read_json(metadata_path)
                mutation(metadata["fixed_version"]["files"][1]["source_package"])
                wb.write_json(metadata_path, metadata)
                with self.assertRaisesRegex(wb.WorkbenchError, "npm 来源未精确匹配"):
                    wb.fixed_versions.sync(wb.fixed_context())

    def test_fixed_accepts_locked_yarn_archive_with_sha1_fragment(self):
        metadata_path, _ = self.add_fixed_record()
        self.add_package_fixed_file(metadata_path)
        metadata = wb.read_json(metadata_path)
        package = metadata["fixed_version"]["versions"][-1]
        package["resolved_url"] = package["resolved_url"].replace(
            "registry.npmjs.org", "registry.yarnpkg.com"
        ) + "#" + package["sha1"]
        metadata["fixed_version"]["files"][1]["source_package"] = dict(package)
        metadata["fixed_version"]["files"][1]["source_url"] = package["resolved_url"]
        wb.write_json(metadata_path, metadata)
        self.assertEqual(wb.fixed_versions.sync(wb.fixed_context()), 1)
        self.assertEqual(wb.validate_dataset(), [])

    def test_fixed_rejects_malformed_npm_archive_even_when_both_records_match(self):
        for mutation in (
            lambda value: value.update(version="^2.2.10"),
            lambda value: value.update(version="01.2.3"),
            lambda value: value.update(version="1.2.3-.."),
            lambda value: value.update(version="1.2.3-alpha..1"),
            lambda value: value.update(version="1.2.3-01"),
            lambda value: value.update(resolved_url={}),
            lambda value: value.update(resolved_url="https://example.test/@example/utils/-/utils-2.2.10.tgz"),
            lambda value: value.update(resolved_url="https://registry.npmjs.org/@example/utils/-/utils-latest.tgz"),
            lambda value: value.update(resolved_url="https://registry.npmjs.org/@example/utils/-/utils-2.2.10.tgz?commit=" + "a" * 40),
            lambda value: value.update(resolved_url="https://registry.yarnpkg.com/@example/utils/-/utils-2.2.10.tgz#" + "c" * 40),
            lambda value: value.update(resolved_url="https://registry.npmjs.org/%40example/utils/-/utils-2.2.10.tgz"),
            lambda value: value.update(resolved_url=" " + value["resolved_url"]),
            lambda value: value.update(resolved_url=value["resolved_url"] + "\n"),
            lambda value: value.update(resolved_url=value["resolved_url"].replace("registry.", "regis\ttry.")),
            lambda value: value.update(resolved_url=value["resolved_url"].replace("/-/", "/-\n/")),
            lambda value: value.update(sha1="not-a-hash"),
            lambda value: value.update(integrity="sha512-not-base64"),
            lambda value: value.pop("integrity"),
        ):
            with self.subTest(mutation=mutation):
                metadata_path, _ = self.add_fixed_record()
                self.add_package_fixed_file(metadata_path)
                metadata = wb.read_json(metadata_path)
                package = metadata["fixed_version"]["versions"][-1]
                mutation(package)
                metadata["fixed_version"]["files"][1]["source_package"] = dict(package)
                metadata["fixed_version"]["files"][1]["source_url"] = package["resolved_url"]
                wb.write_json(metadata_path, metadata)
                with self.assertRaisesRegex(wb.WorkbenchError, "npm 来源未精确匹配"):
                    wb.fixed_versions.sync(wb.fixed_context())

    def test_fixed_rejects_npm_url_mismatch_and_package_path_escape(self):
        for mutation, error in (
            (lambda row: row.update(source_url="https://registry.npmjs.org/@example/utils/-/utils-2.2.11.tgz"), "npm 来源 URL"),
            (lambda row: row.update(upstream_path="../../Package.sol"), "包内来源路径越界"),
            (lambda row: row.update(source_version={"chain": 1}), "同时登记"),
        ):
            with self.subTest(error=error):
                metadata_path, _ = self.add_fixed_record()
                self.add_package_fixed_file(metadata_path)
                metadata = wb.read_json(metadata_path)
                mutation(metadata["fixed_version"]["files"][1])
                wb.write_json(metadata_path, metadata)
                with self.assertRaisesRegex(wb.WorkbenchError, error):
                    wb.fixed_versions.sync(wb.fixed_context())


if __name__ == "__main__":
    unittest.main()
