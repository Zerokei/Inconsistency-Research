"""Temporary-dataset tests for the ALP public reproduction relocation."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

import pytest

import test_workbench as fixtures
import case_metadata
import evaluation_references as refs
import poc_relocations


wb = fixtures.wb
CASE_ID = "dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report"
SOURCE = "buggy/ALP_exp.sol"
ATTACHMENT = "description/assets/ALP_exp.sol"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class RelocationFixture:
    def __init__(self, *, existing_asset: bool = True):
        self.dataset = fixtures.DatasetWorkbenchTests()
        self.dataset.setUp()
        self.old_id = "sample-1"
        self.case_dir = self.dataset.data / "test_cases" / self.old_id
        self.new_case_dir = self.dataset.data / "test_cases" / CASE_ID
        self.case_dir.rename(self.new_case_dir)
        self.case_dir = self.new_case_dir
        manifest = wb.read_json(self.dataset.data / "manifest.json")
        row = manifest["cases"][0]
        row["case_id"] = CASE_ID
        row["directory"] = self.case_dir.relative_to(self.dataset.root).as_posix()
        for key in ("metadata_path", "case_json", "description_html", "detail_path", "detail_ref"):
            if key in row:
                row[key] = row[key].replace(self.old_id, CASE_ID)
        categories = wb.read_json(self.dataset.data / "ac_categories.json")
        for category in categories.values():
            if isinstance(category.get("cases"), dict) and self.old_id in category["cases"]:
                category["cases"][CASE_ID] = category["cases"].pop(self.old_id)
        wb.write_json(self.dataset.data / "ac_categories.json", categories)

        self.source_bytes = ("// public reproduction; not protocol implementation\n"
                             "contract FakePool {\n"
                             "  function swap() external {}\n"
                             "}\n").encode()
        self.vault_bytes = ("contract Vault {\n"
                            "  function withdraw() external {}\n"
                            "}\n").encode()
        source_path = self.case_dir / SOURCE
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_bytes(self.source_bytes)
        (self.case_dir / "buggy/Vault.sol").write_bytes(self.vault_bytes)
        attachment = self.case_dir / ATTACHMENT
        if existing_asset:
            attachment.parent.mkdir(parents=True, exist_ok=True)
            attachment.write_bytes(self.source_bytes)

        source_hash, vault_hash = digest(self.source_bytes), digest(self.vault_bytes)
        sources = [
            {"path": "../buggy/Vault.sol", "sha256": vault_hash, "line_count": 4,
             "source_provenance": "dataset", "source_flags": [], "source_origin": "fixture",
             "reviewed_snippets": [{"start": 2, "end": 3, "sha256": vault_hash,
                                    "provenance": "dataset", "source_path": wb.rel(self.case_dir / "buggy/Vault.sol")}]},
            {"path": "../buggy/ALP_exp.sol", "sha256": source_hash, "line_count": 5,
             "source_provenance": "public-reproduction", "source_flags": ["public-reproduction"],
             "source_origin": "public fixture",
             "reviewed_snippets": [{"start": 1, "end": 5, "sha256": source_hash,
                                    "provenance": "public-reproduction", "source_path": wb.rel(source_path)}]},
        ]
        findings = [{
            "id": "V-1", "description": "Fixture finding.",
            "source_scope": {"files": [{"path": "buggy/Vault.sol", "sha256": vault_hash},
                                         {"path": SOURCE, "sha256": source_hash}],
                             "deployment": {"chain": "BSC", "address": None, "block_number": None,
                                            "contract_role": "direct"}},
            "locations": [
                {"path": "buggy/Vault.sol", "contract": "Vault", "function": "withdraw",
                 "start_line": 2, "end_line": 3, "role": "root_cause"},
                {"path": SOURCE, "contract": "FakePool", "function": "swap",
                 "start_line": 1, "end_line": 5, "role": "context"}],
            "evidence": [
                {"id": "E-vault", "kind": "source", "path": "buggy/Vault.sol", "sha256": vault_hash,
                 "capture_scope": "excerpt", "origin_url": None, "start_line": 2, "end_line": 3,
                 "quote": "  function withdraw() external {}\n}", "supports": ["root_cause"]},
                {"id": "E-alp", "kind": "source", "path": SOURCE, "sha256": source_hash,
                 "capture_scope": "full_document", "origin_url": None, "start_line": 1, "end_line": 5,
                 "quote": self.source_bytes.decode().rstrip("\n"), "supports": ["path"]}],
            "qualifications": [],
            "review": {"status": "draft", "review_type": None, "reviewer": None,
                       "reviewed_at": None, "reviewed_content_sha256": None, "note": "fixture"},
        }]
        self.reference = {"schema_version": 1, "revision": 2, "findings": findings}
        attachments = []
        if existing_asset:
            attachments.append({"path": "assets/ALP_exp.sol", "file": "ALP_exp.sol", "label": "ALP",
                                "detail": "Existing evidence asset", "sha256": source_hash,
                                "source_origin": "old asset origin"})
        expanded = {
            "case_id": CASE_ID, "title": "ALP fixture", "project": "ALP", "dataset": "fixture",
            "audit": "fixture", "severity": "M", "source_url": "https://example.test",
            "sources": sources,
            "source_records": {"attachments": attachments, "fixture": True},
            "fixed_version": {"status": "unknown"},
            "evaluation_reference": self.reference,
        }
        compact, detail_files = case_metadata.split_metadata(expanded, version=3)
        for name, content in detail_files.items():
            path = self.case_dir / "description" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        metadata_path = self.case_dir / "description/case.json"
        wb.write_json(metadata_path, compact)
        vault_file = self.case_dir / "buggy/Vault.sol"
        row["source_files"] = [
            {"path": wb.rel(vault_file), "sha256": vault_hash, "line_count": 4},
            {"path": wb.rel(source_path), "sha256": source_hash, "line_count": 5},
        ]
        row["snippets"] = [
            {"source_path": wb.rel(source_path), "start": 1, "end": 5, "sha256": source_hash,
             "provenance": "public-reproduction"},
            {"source_path": wb.rel(vault_file), "start": 2, "end": 3, "sha256": vault_hash,
             "provenance": "dataset"},
        ]
        row["assets"] = []
        case_metadata.register_details(row, self.case_dir, self.dataset.root, detail_files)
        if existing_asset:
            row["assets"].append({"path": wb.rel(attachment), "sha256": source_hash,
                                  "bytes": len(self.source_bytes), "role": "research-evidence"})
        html = f'''<!doctype html><html><body><article id="case" data-case-id="{CASE_ID}" data-status="classified">
<section id="alp" data-record-type="snippet" data-snippet-index="0" data-source-file="ALP_exp.sol" data-start="1" data-end="5" data-legacy-json='{{"file":"ALP_exp.sol","start":1,"end":5,"notes":[]}}'><a href="../buggy/ALP_exp.sol#L1">source</a><ol>{''.join(f'<li data-line="{i}">{line}</li>' for i,line in enumerate(self.source_bytes.decode().splitlines(),1))}</ol></section>
<section id="vault" data-record-type="snippet" data-snippet-index="1" data-source-file="Vault.sol" data-start="2" data-end="3" data-legacy-json='{{"file":"Vault.sol","start":2,"end":3,"notes":[]}}'><a href="../buggy/Vault.sol#L2">source</a><ol><li data-line="2">  function withdraw() external {{}}</li><li data-line="3">}}</li></ol></section>
<section data-record-type="classification" data-status="classified" data-pattern-ids='["authorization-enforcement-gap"]'><p data-field="summary">Fixture</p><p data-field="reason">Fixture</p></section>
{refs.render(self.reference)}
</article></body></html>'''
        detail_path = self.case_dir / "description/index.html"
        detail_path.write_text(html, encoding="utf-8")
        row["metadata_sha256"] = wb.sha256(metadata_path)
        row["detail_sha256"] = wb.sha256(detail_path)
        row["case_json_sha256"] = row["metadata_sha256"]
        row["description_sha256"] = row["detail_sha256"]
        row["evaluation_reference"] = refs.summary(self.reference)
        manifest["evaluation_references"] = {"schema_version": 1, "cases": 1, "findings": 1,
                                              "by_review_status": {"draft": 1}}
        wb.write_json(self.dataset.data / "manifest.json", manifest)
        self.plan_run = self.dataset.site / "poc-relocation-runs/fixture"
        self.plan_run.mkdir(parents=True)
        self.source_hash = source_hash
        self.source_path = source_path
        self.attachment_path = attachment
        self.metadata_path = metadata_path
        self.html_path = detail_path
        self.source_records_path = self.case_dir / "description/assets/source-records.json"
        self.reference_path = self.case_dir / "description/assets/evaluation-reference.json"
        self.seal_plan()

    def seal_plan(self, mutate=None):
        manifest_path = self.dataset.data / "manifest.json"
        parent = {
            "manifest_sha256": wb.sha256(manifest_path),
            "categories_sha256": wb.sha256(self.dataset.data / "ac_categories.json"),
            "metadata_sha256": wb.sha256(self.metadata_path),
            "html_sha256": wb.sha256(self.html_path),
            "reference_revision": self.reference["revision"],
            "reference_sha256": refs.digest(self.reference),
            "source_records_sha256": wb.sha256(self.source_records_path),
            "reference_file_sha256": wb.sha256(self.reference_path),
        }
        plan = {"schema_version": 1, "case_id": CASE_ID, "source_path": SOURCE,
                "attachment_path": ATTACHMENT, "sha256": self.source_hash, "parent": parent,
                "old_to_new_ids": [{"old_id": "V-1", "new_ids": ["V-1"]}]}
        if mutate:
            mutate(plan)
        wb.write_json(self.plan_run / "plan.json", plan)
        wb.write_json(self.plan_run / "integrity.json", {"schema_version": 1,
            "files_sha256": {"plan.json": wb.sha256(self.plan_run / "plan.json")}})

    def close(self):
        self.dataset.tearDown()


@pytest.fixture
def fixture():
    value = RelocationFixture()
    try:
        yield value
    finally:
        value.close()


def run_relocation(fixture):
    with patch.object(wb, "validate_dataset", return_value=[]):
        return poc_relocations.relocate(wb.fixed_context(), fixture.plan_run, "PoC 仅作为公开复现材料保存。")


def test_transaction_moves_poc_and_keeps_attachment_evidence(fixture):
    assert run_relocation(fixture) == 1
    assert not fixture.source_path.exists()
    assert fixture.attachment_path.read_bytes() == fixture.source_bytes
    metadata = case_metadata.expand_metadata(wb.read_json(fixture.metadata_path), fixture.case_dir,
                                             wb.case_manifest(wb.read_json(fixture.dataset.data / "manifest.json"))[CASE_ID])
    assert all(s["path"] != "../" + SOURCE for s in metadata["sources"])
    attachments = [x for x in metadata["source_records"]["attachments"] if x.get("path") == "assets/ALP_exp.sol"]
    assert len(attachments) == 1
    assert attachments[0]["source_provenance"] == "public-reproduction"
    assert attachments[0]["source_path"].endswith("/description/assets/ALP_exp.sol")
    assert metadata["evaluation_reference"]["revision"] == 3
    finding = metadata["evaluation_reference"]["findings"][0]
    assert all(x["path"] != SOURCE for x in finding["source_scope"]["files"])
    assert all(x["path"] != SOURCE for x in finding["locations"])
    evidence = next(x for x in finding["evidence"] if x["id"] == "E-alp")
    assert evidence["kind"] == "secondary" and evidence["path"] == ATTACHMENT
    assert evidence["quote"] == fixture.source_bytes.decode().rstrip("\n")
    assert evidence["supports"] == ["path"]
    manifest = wb.read_json(fixture.dataset.data / "manifest.json")
    row = wb.case_manifest(manifest)[CASE_ID]
    assert all(x["path"] != wb.rel(fixture.source_path) for x in row["source_files"])
    assert any(x["path"] == wb.rel(fixture.attachment_path) for x in row["assets"])
    assert len(row["snippets"]) == 1 and row["snippets"][0]["source_path"].endswith("/Vault.sol")
    page = fixture.html_path.read_text()
    assert "assets/ALP_exp.sol#L1" in page
    assert 'data-record-type="evidence-snippet"' in page
    assert page.count('data-record-type="snippet"') == 1
    assert (fixture.plan_run / "applied.json").is_file()


def test_build_site_accepts_evidence_only_poc_snippet(fixture):
    run_relocation(fixture)
    with patch.object(wb, "validate_dataset", return_value=[]):
        output = wb.build_site()
    assert (output / "assets/data.js").is_file()


def test_creates_missing_asset_and_rolls_back_on_validation_failure(fixture):
    fixture.attachment_path.unlink()
    fixture.seal_plan()
    with patch.object(wb, "validate_dataset", return_value=["forced validation failure"]):
        with pytest.raises(wb.WorkbenchError, match="迁移后校验失败"):
            poc_relocations.relocate(wb.fixed_context(), fixture.plan_run, "fixture rollback")
    assert fixture.source_path.read_bytes() == fixture.source_bytes
    assert not fixture.attachment_path.exists()
    assert fixture.metadata_path.read_bytes() == (fixture.case_dir / "description/case.json").read_bytes()
    assert (fixture.plan_run / "failed.json").is_file()
    assert not (fixture.plan_run / "applied.json").exists()


def test_rejects_non_poc_source(fixture):
    expanded = case_metadata.expand_metadata(wb.read_json(fixture.metadata_path), fixture.case_dir,
                                             wb.case_manifest(wb.read_json(fixture.dataset.data / "manifest.json"))[CASE_ID])
    expanded["sources"][1]["source_provenance"] = "dataset"
    expanded["sources"][1]["source_flags"] = []
    compact, files = case_metadata.split_metadata(expanded, version=3)
    for name, content in files.items():
        (fixture.case_dir / "description" / name).write_bytes(content)
    wb.write_json(fixture.metadata_path, compact)
    manifest = wb.read_json(fixture.dataset.data / "manifest.json")
    row = wb.case_manifest(manifest)[CASE_ID]
    row["metadata_sha256"] = wb.sha256(fixture.metadata_path)
    row["case_json_sha256"] = row["metadata_sha256"]
    for asset in row["assets"]:
        if asset["path"].endswith("source-records.json"):
            asset["sha256"] = wb.sha256(fixture.source_records_path)
            asset["bytes"] = fixture.source_records_path.stat().st_size
    wb.write_json(fixture.dataset.data / "manifest.json", manifest)
    fixture.seal_plan()
    with pytest.raises(wb.WorkbenchError, match="public-reproduction"):
        run_relocation(fixture)


def test_rejects_poc_root_cause(fixture):
    expanded = case_metadata.expand_metadata(wb.read_json(fixture.metadata_path), fixture.case_dir,
                                             wb.case_manifest(wb.read_json(fixture.dataset.data / "manifest.json"))[CASE_ID])
    expanded["evaluation_reference"]["findings"][0]["locations"][1]["role"] = "root_cause"
    compact, files = case_metadata.split_metadata(expanded, version=3)
    for name, content in files.items():
        (fixture.case_dir / "description" / name).write_bytes(content)
    wb.write_json(fixture.metadata_path, compact)
    manifest = wb.read_json(fixture.dataset.data / "manifest.json")
    row = wb.case_manifest(manifest)[CASE_ID]
    row["metadata_sha256"] = wb.sha256(fixture.metadata_path)
    row["case_json_sha256"] = row["metadata_sha256"]
    for asset in row["assets"]:
        if asset["path"].endswith("evaluation-reference.json") or asset["path"].endswith("source-records.json"):
            path = wb.ROOT / asset["path"]
            asset["sha256"] = wb.sha256(path)
            asset["bytes"] = path.stat().st_size
    wb.write_json(fixture.dataset.data / "manifest.json", manifest)
    fixture.reference = expanded["evaluation_reference"]
    fixture.seal_plan()
    with pytest.raises(wb.WorkbenchError, match="root_cause"):
        run_relocation(fixture)


def test_rejects_attachment_conflict_and_seal_tamper(fixture):
    fixture.attachment_path.write_bytes(b"different bytes")
    fixture.seal_plan()
    with pytest.raises(wb.WorkbenchError, match="已有附件"):
        run_relocation(fixture)
    fixture.attachment_path.write_bytes(fixture.source_bytes)
    (fixture.plan_run / "plan.json").write_bytes(b"{}");
    with pytest.raises(wb.WorkbenchError, match="哈希不符"):
        run_relocation(fixture)


def test_rejects_symlink_and_noncanonical_plan_path(fixture):
    (fixture.plan_run / "plan.json").unlink()
    (fixture.plan_run / "plan.json").symlink_to(fixture.dataset.data / "manifest.json")
    with pytest.raises(wb.WorkbenchError, match="符号链接"):
        run_relocation(fixture)


def test_rejects_traversal_and_stale_parent(fixture):
    fixture.seal_plan(lambda plan: plan.update(source_path="buggy/../buggy/ALP_exp.sol"))
    with pytest.raises(wb.WorkbenchError, match="固定入口"):
        run_relocation(fixture)
    fixture.seal_plan()
    categories_path = fixture.dataset.data / "ac_categories.json"
    categories = wb.read_json(categories_path)
    categories["fixture mutation"] = True
    wb.write_json(categories_path, categories)
    with pytest.raises(wb.WorkbenchError, match="categories_sha256"):
        run_relocation(fixture)
