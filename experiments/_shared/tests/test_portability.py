"""Relocation must preserve evidence, typed identities and the no-inference path."""
import hashlib
import json
from pathlib import Path
import shutil

import pytest

from src.artifacts import read_json, resolve_path, translate_paths, write_json
from src.checkpoint import ROOT, verify


@pytest.fixture
def relocated(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    index = new / "experiments/04-test/requests/eval/index.json"
    index.parent.mkdir(parents=True)
    index.write_text(json.dumps({"sample_path": str(old / "experiments/04-test/sample.json")}))
    return old, new


def test_legacy_prefix_is_rebased_even_if_old_files_still_exist(relocated, monkeypatch, tmp_path):
    old, new = relocated
    output = old / "experiments/04-test/results/raw/report.txt"
    output.parent.mkdir(parents=True)
    output.write_text("Do not read from the previous checkout")
    monkeypatch.chdir(tmp_path)
    assert resolve_path(str(output), new) == new / output.relative_to(old)
    assert resolve_path("experiments/04-test/results/raw/report.txt", new) == new / output.relative_to(old)
    assert resolve_path(old / "datasets/Code4rena/a/source_code/A.sol", new) == new / "datasets/raw/2021-2024/Code4rena/a/source_code/A.sol"
    assert resolve_path("datasets/DeFiHackLabsCVEs/chain@addr/source_code/A.sol", new) == new / "datasets/raw/2021-2024/DeFiHackLabsCVEs/chain@addr/source_code/A.sol"
    assert resolve_path("datasets/metadata/code4rena.json", new) == new / "datasets/raw/2021-2024/metadata/code4rena.json"
    with pytest.raises(ValueError, match="escapes"):
        resolve_path("../outside.txt", new)


def test_explicit_external_locations_stay_external(relocated, tmp_path):
    _, new = relocated
    external = tmp_path / "external/datasets/Code4rena/a/ground_truth/ground_truth.md"
    assert resolve_path(external, new) == external


def test_only_filesystem_metadata_is_translated(relocated):
    old, new = relocated
    data = {"output_path": str(old / "experiments/04-test/responses/eval/a.json"),
            "prompt": f"Verbatim /{old}/contract.sol", "instructions": "Original instructions",
            "output_schema": {"path": "schema property, not a filesystem path"},
            "source_files": [{"path": "A.sol", "sha256": "frozen hash"}],
            "private_metadata": {"reports": [{"path": str(old / "experiments/01-base/report.txt"),
                                               "model": "original", "status": "ok"}]}}
    moved = translate_paths(data, new, portable=True)
    assert moved["output_path"] == "experiments/04-test/responses/eval/a.json"
    assert moved["private_metadata"]["reports"][0]["path"] == "experiments/01-base/report.txt"
    for key in ("prompt", "instructions", "output_schema", "source_files"):
        assert moved[key] == data[key]


def test_new_requests_are_relative_and_legacy_requests_remain_byte_identical(relocated):
    old, new = relocated
    path = new / "experiments/04-test/requests/eval/a.json"
    request = {"output_path": str(old / "experiments/04-test/responses/eval/a.json"), "prompt": "unchanged"}
    original = (json.dumps(request, indent=4) + "\n\n").encode()
    path.write_bytes(original)
    write_json(path, translate_paths(request, new), new, immutable=True)
    assert path.read_bytes() == original
    fresh = path.with_name("fresh.json")
    write_json(fresh, request, new, immutable=True)
    assert json.loads(fresh.read_text())["output_path"] == "experiments/04-test/responses/eval/a.json"
    assert Path(read_json(fresh, new)["output_path"]).is_relative_to(new)
    with pytest.raises(ValueError, match="existing request changed"):
        write_json(path, {**request, "prompt": "tampered"}, new, immutable=True)
    assert path.read_bytes() == original


def test_reading_legacy_dataset_paths_resolves_canonical_bytes_without_rewriting_json(tmp_path):
    root = tmp_path / "checkout"
    source = root / "datasets/raw/2021-2024/Code4rena/a/source_code/A.sol"
    source.parent.mkdir(parents=True)
    source.write_text("contract A {}\n", encoding="utf-8")
    request = root / "experiments/02-test/requests/detection/a.json"
    request.parent.mkdir(parents=True)
    frozen_bytes = b'{"source_path": "datasets/Code4rena/a/source_code/A.sol"}\n'
    request.write_bytes(frozen_bytes)

    loaded = read_json(request, root)

    assert resolve_path(loaded["source_path"], root) == source.resolve()
    assert request.read_bytes() == frozen_bytes


def test_boolean_and_integer_are_distinct_artifact_values(tmp_path):
    path = tmp_path / "request.json"
    write_json(path, {"delegation_enabled": False}, tmp_path)
    with pytest.raises(ValueError, match="existing request changed"):
        write_json(path, {"delegation_enabled": 0}, tmp_path, immutable=True)
    write_json(path, {"delegation_enabled": 0}, tmp_path)
    assert type(json.loads(path.read_text())["delegation_enabled"]) is int


def test_entire_saved_checkpoint_survives_relocation_without_model_calls(tmp_path, monkeypatch):
    clone = tmp_path / "different-checkout-name"
    for name in ("experiments", "datasets"):
        shutil.copytree(
            ROOT / name,
            clone / name,
            ignore=shutil.ignore_patterns("__pycache__", ".git", ".sites-runtime"),
        )
    archive_dir = clone / "misc/archives"
    archive_dir.mkdir(parents=True)
    shutil.copy2(ROOT / "misc/archives/datasets-before-flat-20261029.tar.gz", archive_dir)
    # Clone the canonical shared source location into the legacy layout expected
    # by the relocated-checkpoint fixture; the checkout no longer needs ROOT/src.
    shutil.copytree(
        ROOT / "experiments/_shared/src",
        clone / "src",
        ignore=shutil.ignore_patterns("__pycache__", ".git", ".sites-runtime"),
    )
    historical = [p for p in (clone / "experiments").rglob("*") if p.is_file() and p.suffix != ".py"]
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in historical}

    def forbid(*args, **kwargs):
        pytest.fail("Relocation verification must be offline and never call a model")

    monkeypatch.setattr("subprocess.run", forbid)
    monkeypatch.chdir(tmp_path)
    result = verify(clone)
    assert result["model_calls"] == 0
    assert result["runtime_checks_passed"]
    assert result["historical_artifact_hashes_verified"] == 237
    assert all(e["scores_match"] for e in result["experiments"])
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in historical} == before
    output = next((clone / "experiments/02-astra-medium-pilot/results/raw").rglob("*.txt"))
    output.write_text("Corrupted during migration")
    with pytest.raises(RuntimeError, match="Existing incomplete or different run"):
        verify(clone)
