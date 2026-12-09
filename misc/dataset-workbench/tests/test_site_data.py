import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "site_data.py"
SPEC = importlib.util.spec_from_file_location("dataset_site_data", MODULE_PATH)
site_data = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(site_data)


class SiteDataTests(unittest.TestCase):
    def test_formalization_metadata_derives_progress_without_changing_categories(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            metadata_path = root / "misc/dataset-workbench/formalization.json"
            metadata_path.parent.mkdir(parents=True)
            metadata_path.write_text(json.dumps({
                "schemaVersion": 1,
                "formalizationVersion": "0.4",
                "status": "draft",
                "essenceDefinition": "权限控制漏洞的本质，是控制权被无授权依据的主体实际行使。",
                "majorPatterns": [{
                    "id": "config-transition",
                    "name": "配置转换",
                    "formula": "U_P(e)",
                    "plainDefinition": "事件构成未授权敏感转换。",
                    "eventDefinition": "e = <a, f>",
                    "expandedFormula": "U_P(e) iff not Permit_P(a, e)",
                    "symbols": [{"symbol": "e", "meaning": "转换事件"}],
                    "expandedSymbols": [{"symbol": "a", "meaning": "有效主体"}],
                    "witnessModel": {
                        "formula": "W(v) = {e | U_P(e)}",
                        "partitionFormula": "W(v) = W0(v) union W1(v)",
                        "symbols": [{"symbol": "v", "meaning": "finding"}],
                        "sets": [
                            {"symbol": "W₀", "formula": "not established"},
                            {"symbol": "W₁", "formula": "established"},
                        ],
                    },
                    "minorPatterns": [
                        {"id": "first", "name": "首次", "formula": "W₀ != empty",
                         "witnessFormula": "W₀", "sourceCategoryIds": ["first-config"]},
                        {"id": "overwrite", "name": "覆盖", "formula": "W₁ != empty",
                         "witnessFormula": "W₁", "sourceCategoryIds": ["overwrite-config"]},
                    ],
                    "relatedCategoryIds": ["implementation"],
                    "reviewedCaseIds": ["case-first"],
                }],
            }), encoding="utf-8")
            categories = {
                "first-config": {"id": "first-config", "name": "First", "label": "首次配置"},
                "overwrite-config": {"id": "overwrite-config", "name": "Overwrite", "label": "既有覆盖"},
                "implementation": {"id": "implementation", "name": "Implementation", "label": "共享实现"},
            }
            records = {
                "case-first": {"pattern_ids": ["first-config"]},
                "case-overwrite": {"pattern_ids": ["overwrite-config"]},
                "case-both": {"pattern_ids": ["first-config", "overwrite-config"]},
            }

            result = site_data._compile_formalization(root, categories, records)

            self.assertIsNotNone(result)
            self.assertEqual(result["stats"], {
                "majorPatternCount": 1,
                "mappedCategoryCount": 2,
                "totalCategoryCount": 3,
                "candidateCaseCount": 3,
                "reviewedCaseCount": 1,
            })
            self.assertEqual(
                result["essenceDefinition"],
                "权限控制漏洞的本质，是控制权被无授权依据的主体实际行使。",
            )
            major = result["majorPatterns"][0]
            self.assertEqual(major["mappedMembershipCount"], 4)
            self.assertEqual(major["candidateCaseCount"], 3)
            self.assertEqual(major["minorPatterns"][0]["sourceCategories"][0]["caseCount"], 2)
            self.assertEqual(major["relatedCategories"][0]["label"], "共享实现")

    def test_compile_rehydrates_semantic_html_and_emits_exact_registered_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dist = root / "dist"
            case_id = "sample-case"
            case_dir = root / "datasets/test_cases" / case_id
            description = case_dir / "description"
            source_path = case_dir / "buggy/Vault.sol"
            description.mkdir(parents=True)
            source_path.parent.mkdir(parents=True)
            source = b"contract Vault {\n  function withdraw() external {}\n}\n"
            source_path.write_bytes(source)
            digest = hashlib.sha256(source).hexdigest()
            source_records = {"identity": {"project": "Vault from detail", "finding": "M-01", "functionDisplay": "withdraw"},
                              "raw_metadata": [{"Function": "withdraw", "Repo": "Vault repo"}]}
            source_records_path = description / "assets/source-records.json"
            source_records_path.parent.mkdir(parents=True, exist_ok=True)
            source_records_path.write_text(json.dumps(source_records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            metadata = {
                "metadata_schema_version": 2,
                "case_id": case_id,
                "title": "Vault withdrawal authorization",
                "dataset": "Code4rena",
                "audit": "contest-v1",
                "severity": "M",
                "source_url": "https://example.test/report",
                "sources": [{"path": "../buggy/Vault.sol", "sha256": digest,
                             "source_provenance": "审计仓库源码", "source_flags": []}],
                "source_records": "assets/source-records.json",
            }
            (description / "case.json").write_text(json.dumps(metadata), encoding="utf-8")
            html = f'''<!doctype html><html><body><article id="case" data-case-id="{case_id}">
<p data-field="shortDescription" data-legacy-json='"简要说明"'>简要说明</p>
<section data-record-type="background" data-field="background"><div data-field="background" data-legacy-json='["背景说明"]'>背景说明</div></section>
<section data-record-type="roles" data-field="roles"><div data-field="roles" data-legacy-json='[{{"actor":"Alice","role":"owner"}}]'>Alice</div></section>
<section data-record-type="description" data-field="description"><div data-field="description" data-legacy-json='["说明"]'>说明</div></section>
<section data-record-type="steps" data-field="steps"><div data-field="steps" data-legacy-json='["触发"]'>触发</div></section>
<section data-record-type="fix" data-field="fix"><div data-field="fix" data-legacy-json='["修复"]'>修复</div></section>
<section data-record-type="operation-comparison" data-field="operationComparison" data-legacy-json='{{"title":"对照","columns":["操作"],"rows":[]}}'><table></table></section>
<section data-record-type="primary-sources" data-legacy-json='[{{"label":"报告","url":"https://example.test/report"}}]'><ul></ul></section>
<section data-record-type="detail-field" data-field="fixCode"><pre data-field="fixCode" data-legacy-json='"require(owner);"'>require(owner);</pre></section>
<section data-record-type="snippet"><article id="snippet-0" data-record-type="snippet" data-snippet-index="0" data-source-file="Vault.sol" data-start="2" data-end="2" data-legacy-json='{{"file":"Vault.sol","contract":"Vault","start":2,"end":2,"notes":[{{"from":2,"title":"检查","text":"权限校验"}}]}}'><h3>Vault.sol</h3><span class="source-line" id="snippet-0-L2"><span class="line-no">2</span>  function withdraw() external {{}}</span></article></section>
<details data-record-type="confirmation" data-legacy-json='{{"date":"2026-10-01"}}'><summary>确认</summary><p>用户确认</p></details>
<section data-record-type="review-history"><details data-record-type="review-event" data-date="2026-10-02" data-legacy-json='{{"date":"2026-10-02"}}'><summary>复核</summary></details></section>
<section data-record-type="attachments"><figure><img src="assets/diagram.svg" alt="图"><a href="assets/diagram.svg">下载</a></figure></section>
</article></body></html>'''
            (description / "index.html").write_text(html, encoding="utf-8")
            row = {
                "case_id": case_id, "case_json": "datasets/test_cases/sample-case/description/case.json",
                "description_html": "datasets/test_cases/sample-case/description/index.html",
                "directory": "datasets/test_cases/sample-case", "dataset": "Code4rena", "audit": "contest-v1",
                "project": "Vault", "ref": "M-01", "severity": "M", "status": "classified",
                "pattern_ids": ["gap"], "ground_truth": {"summary": "摘要", "reason": "纳入理由"},
                "source_files": [{"path": "datasets/test_cases/sample-case/buggy/Vault.sol", "sha256": digest,
                                  "reviewed_snippets": [{"start": 2, "end": 2, "source_path": "datasets/test_cases/sample-case/buggy/Vault.sol"}]}],
                "assets": [{"path": "datasets/test_cases/sample-case/description/assets/source-records.json",
                            "sha256": hashlib.sha256(source_records_path.read_bytes()).hexdigest(),
                            "bytes": source_records_path.stat().st_size}],
                "snippets": [{"start": 2, "end": 2, "source_path": "datasets/test_cases/sample-case/buggy/Vault.sol", "provenance": "dataset"}],
            }
            categories = {"gap": {"id": "gap", "name": "Authorization Enforcement Gap", "label": "鉴权约束失效",
                                  "number": 7, "definition": "定义", "cases": {case_id: {"summary": "逐标签摘要"}}}}
            result = site_data.compile_atlas(
                root, dist, {"cases": [row], "counts": {"test_cases": 1}}, categories, {case_id: row}
            )
            self.assertEqual(result["patterns"][0]["number"], 1)
            self.assertIsNone(result["formalization"])
            self.assertEqual(len(result["cases"]), 1)
            case = result["cases"][0]
            self.assertEqual(case["classification"]["reason"], "纳入理由")
            self.assertEqual(case["project"], "Vault from detail")
            self.assertEqual(case["classification"]["patternSummaries"]["gap"], "逐标签摘要")
            self.assertEqual(case["detail"]["background"], ["背景说明"])
            self.assertEqual(case["detail"]["fixCode"], "require(owner);")
            self.assertEqual(case["detail"]["operationComparison"]["title"], "对照")
            self.assertEqual(case["snippets"][0]["lines"], ["  function withdraw() external {}"])
            self.assertEqual(case["snippets"][0]["notes"][0]["text"], "权限校验")
            snippet = case["snippets"][0]
            self.assertEqual(snippet["source"], f"sources/{digest}.html")
            self.assertEqual(snippet["sourcePath"], "datasets/test_cases/sample-case/buggy/Vault.sol")
            self.assertEqual(snippet["sourceSha256"], digest)
            source_html = dist / snippet["source"]
            self.assertTrue(source_html.is_file())
            self.assertIn('id="L2"', source_html.read_text(encoding="utf-8"))
            source_lines = source.decode("utf-8").splitlines()
            self.assertEqual(snippet["lines"], source_lines[snippet["start"] - 1:snippet["end"]])
            self.assertEqual((dist / "sources" / f"{digest}.sol").read_bytes(), source)
            self.assertIn('id="L2"', (dist / "sources" / f"{digest}.html").read_text(encoding="utf-8"))
            self.assertIn("cases/sample-case/description/assets/diagram.svg", case["supplementalHtml"])
            self.assertIn("data-record-type=\"confirmation\"", case["supplementalHtml"])
            self.assertNotIn("<script", case["supplementalHtml"])
            self.assertEqual(result["entries"][0]["function"], "withdraw")
            self.assertEqual(result["entries"][0]["url"], "cases/sample-case.html")

            source_records_path.write_text('{"identity":{"project":"tampered"}}\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "asset|sha256|bytes"):
                site_data.compile_atlas(
                    root, dist, {"cases": [row], "counts": {"test_cases": 1}}, categories, {case_id: row}
                )


if __name__ == "__main__":
    unittest.main()

