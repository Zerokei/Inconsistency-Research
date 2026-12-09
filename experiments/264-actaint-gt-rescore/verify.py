"""Verify the frozen GT review, original ACTaint reports, and matrix membership offline."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
import coverage_matrix as matrix


def checked(path, digest):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"文件哈希不符 {path}")
    return raw


def verify():
    manifest = matrix.read(HERE / "manifest.json")
    raw = gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes())
    assert sha256(raw).hexdigest() == manifest["registry_sha256"]
    registry = json.loads(raw)
    assert registry["registry_version"] == manifest["registry_version"]
    for path, digest in manifest["files"].items():
        checked(ROOT / path, digest)

    index = ROOT / manifest["report_index"]
    samples = {r["case_id"]: r for r in matrix.read(index)["cases"]}
    sources = {r["case_id"]: r for r in matrix.read(ROOT / manifest["historical_source_map"])["cases"]}
    cohort = {c["case_id"]: c for c in registry["cases"] if c["status"] == "classified"}
    review = matrix.read(HERE / "adjudications.json")
    records = {(r["case"], r["finding"]): r for r in review["reviews"]}
    assert cohort.keys() == manifest["cases"].keys() and len(cohort) == review["case_count"]
    assert len(review["reviews"]) == len(records) == review["finding_count"]
    old_id_file = next(path for path in manifest["files"] if path.endswith("/fixed-gt-identities.json"))
    old_ids = {(f["case_id"], f["reference_id"]) for f in matrix.read(ROOT / old_id_file)["references"]}
    for case_id, case in cohort.items():
        assert case["directory"] == "datasets/test_cases/" + case_id
        sample = samples[case_id]
        folder = index.parent / sample["prepared"]
        prepared = json.loads(checked(folder / "prepared.json", sample["prepared_sha256"]))
        pin = manifest["cases"][case_id]
        assert prepared["files_sha256"]["bundle.json"] == pin["bundle_sha256"]
        bundle = json.loads(checked(folder / "bundle.json", pin["bundle_sha256"]))
        assert bundle["case_complete"] and bundle["case_id"] == case_id
        assert bundle["sample_id"] == sample["sample_id"] == pin["sample"] == sources[case_id]["opaque_alias"]
        assert len(bundle["report_blocks"]) == sample["report_block_count"]
        blocks = {b["id"]: b for b in bundle["report_blocks"]}
        metadata = json.loads(checked(ROOT / case["metadata_path"], case["metadata_sha256"]))
        for f in metadata["evaluation_reference"]["judge"]:
            key = (case_id, f["id"])
            r = records.pop(key)
            assert r["description_sha256"] == sha256(f["description"].encode()).hexdigest()
            assert r["new_gt"] == (key not in old_ids)
            assert r["status"] in {"hit", "miss"} and r["reason"].strip()
            assert set(r["blocks"]) <= blocks.keys()
            if r["status"] == "hit":
                assert any(blocks[b]["kind"] == "taint_final" for b in r["blocks"])
    assert not records
    data = matrix.collect(ROOT, registry)
    groups = Counter((bool(r["hits"]), r["actaint"]["hit"]) for r in data["rows"])
    print(f'GT {review["finding_count"]} · 根因 {len(data["rows"])} · ACTaint 命中 {data["actaint"]["tp"]}')
    print(f'双方 {groups[True, True]} · 仅 Scanner {groups[True, False]} · '
          f'仅 ACTaint {groups[False, True]} · 双方均未命中 {groups[False, False]}')


if __name__ == "__main__":
    verify()
