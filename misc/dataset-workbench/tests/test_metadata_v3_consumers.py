"""Mutation consumers preserve the committed v2/v3 metadata envelope."""
from copy import deepcopy
import hashlib

import test_workbench as fixtures
from test_source_supplements import supplement_run, reseal, wb
import case_metadata
import source_supplements


def _externalize(dataset, case_dir, version):
    metadata_path = case_dir / "description/case.json"
    metadata = wb.read_json(metadata_path)
    metadata["source_records"] = {"origin": "fixture provenance", "nested": {"keep": True}}
    compact, files = case_metadata.split_metadata(metadata, version=version)
    manifest, _, rows = wb.load_state()
    row = rows[metadata["case_id"]]
    for relative, content in files.items():
        target = case_dir / "description" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    case_metadata.register_details(row, case_dir, wb.ROOT, files)
    wb.write_json(metadata_path, compact)
    for key in ("case_json_sha256", "metadata_sha256"):
        if key in row:
            row[key] = wb.sha256(metadata_path)
    manifest["metadata_layout"] = {
        "schema_version": version,
        "detail_paths": case_metadata.DETAIL_PATHS,
        "run": f"fixture-v{version}",
        "cases": 1,
    }
    wb.write_json(dataset.data / "manifest.json", manifest)
    return metadata


def _refresh_supplement_parent(dataset, run, case_dir):
    manifest, _, _ = wb.load_state()
    plan = wb.read_json(run / "plan.json")
    metadata = wb.read_json(case_dir / "description/case.json")
    reference = case_metadata.expand_metadata(metadata, case_dir, wb.case_manifest(manifest)["sample-1"])["evaluation_reference"]
    plan["parent"].update(
        manifest_sha256=wb.sha256(dataset.data / "manifest.json"),
        metadata_sha256=wb.sha256(case_dir / "description/case.json"),
        html_sha256=wb.sha256(case_dir / "description/index.html"),
        reference_revision=reference["revision"],
        reference_sha256=__import__("evaluation_references").digest(reference),
    )
    wb.write_json(run / "plan.json", plan)
    reseal(run)


def test_source_supplement_keeps_v2_envelope(supplement_run):
    dataset, run, case_dir = supplement_run
    _externalize(dataset, case_dir, 2)
    _refresh_supplement_parent(dataset, run, case_dir)

    assert source_supplements.sync(wb.fixed_context(), run, "preserve v2 fixture") == 1
    raw = wb.read_json(case_dir / "description/case.json")
    _, _, rows = wb.load_state()
    expanded = case_metadata.expand_metadata(raw, case_dir, rows["sample-1"])
    assert raw["metadata_schema_version"] == 2
    assert expanded["source_records"]["origin"] == "fixture provenance"
    assert expanded["source_records"]["source_supplements"]


def test_source_supplement_preserves_full_v3_source_records_envelope(supplement_run):
    dataset, run, case_dir = supplement_run
    original = _externalize(dataset, case_dir, 3)
    original_sources = deepcopy(original["sources"])
    _refresh_supplement_parent(dataset, run, case_dir)

    assert source_supplements.sync(wb.fixed_context(), run, "preserve v3 fixture") == 1
    raw = wb.read_json(case_dir / "description/case.json")
    _, _, rows = wb.load_state()
    expanded = case_metadata.expand_metadata(raw, case_dir, rows["sample-1"])
    assert raw["metadata_schema_version"] == 3
    assert expanded["sources"][:-1] == original_sources
    assert expanded["source_records"]["origin"] == "fixture provenance"
    assert expanded["source_records"]["source_supplements"]


def test_fixed_sync_does_not_drop_v3_source_records_envelope():
    dataset = fixtures.DatasetWorkbenchTests()
    dataset.setUp()
    try:
        case_dir = dataset.data / "test_cases/sample-1"
        dataset.add_fixed_record()
        _externalize(dataset, case_dir, 3)

        assert wb.fixed_versions.sync(wb.fixed_context()) == 1
        raw = wb.read_json(case_dir / "description/case.json")
        _, _, rows = wb.load_state()
        expanded = case_metadata.expand_metadata(raw, case_dir, rows["sample-1"])
        assert raw["metadata_schema_version"] == 3
        assert expanded["fixed_version"]["summary"] == "入口补充所有者检查。"
        assert expanded["source_records"]["origin"] == "fixture provenance"
        assert expanded["sources"] == wb.read_json(case_dir / "description/assets/source-records.json")["sources"]
        assert wb.validate_dataset() == []
    finally:
        dataset.tearDown()
