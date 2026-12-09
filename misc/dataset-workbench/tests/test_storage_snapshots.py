import copy
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import pytest
import test_workbench as fixtures


snapshots = fixtures.wb.storage_snapshots
EXAMPLE = Path(__file__).resolve().parents[1] / "examples/storage-snapshot-v2.json"


@pytest.fixture
def dataset():
    fixture = fixtures.DatasetWorkbenchTests()
    fixture.setUp()
    try:
        yield fixture
    finally:
        fixture.tearDown()


def test_register_freeze_and_revise_example(dataset):
    wb = fixtures.wb
    folder = dataset.data / "test_cases/sample-1" / snapshots.DIRECTORY
    folder.mkdir()
    first = folder / "pre-tx-r1.json"
    first.write_bytes(EXAMPLE.read_bytes())
    manifest = dataset.data / "manifest.json"
    before = manifest.read_bytes()
    assert wb.register_storage_snapshot("sample-1", first.name, check_only=True) == 1
    assert manifest.read_bytes() == before
    assert wb.register_storage_snapshot("sample-1", first.name) == 1
    assert (wb.SNAPSHOTS / "manifest.v1.json").read_bytes() == before
    registered = manifest.read_bytes()
    assert wb.register_storage_snapshot("sample-1", first.name) == 0
    assert manifest.read_bytes() == registered
    more = wb.read_json(first)
    more["storage"] = more["storage"][:1]
    second = folder / "pre-tx-r2.json"
    wb.write_json(second, more)
    assert wb.register_storage_snapshot("sample-1", second.name) == 1
    assert wb.validate_dataset() == []
    after = manifest.read_bytes()
    first.write_bytes(second.read_bytes())
    with pytest.raises(wb.WorkbenchError, match="不一致"):
        wb.register_storage_snapshot("sample-1", first.name)
    assert manifest.read_bytes() == after
    assert any("sha256 mismatch" in error for error in wb.validate_dataset())


def test_invalid_facts_and_times():
    sample = json.loads(EXAMPLE.read_bytes())
    case = {"directory": "datasets/test_cases/example", "source_files": [
        {"path": "datasets/test_cases/example/buggy/Vault.sol"}]}
    def reject(change):
        instance = copy.deepcopy(sample)
        change(instance)
        with pytest.raises(ValueError):
            snapshots.validate(json.dumps(instance).encode(), case)
    reject(lambda x: x["at"].pop("transaction_hash"))
    reject(lambda x: x["at"].update(position="block_end"))
    reject(lambda x: x["at"].update(position="latest"))
    reject(lambda x: x["storage"].append(x["storage"][0]))
    reject(lambda x: x["storage"][0].update(word=None))
    reject(lambda x: x["storage"][0].update(instance="unbound"))
    reject(lambda x: x["storage"][0]["fields"][1].update(offset_bytes=19))
    reject(lambda x: x["storage"][0]["fields"][0].update(offset_bytes=24))
    reject(lambda x: x["storage"][0]["fields"][0].update(source_unit="buggy/Wrong.sol"))
    reject(lambda x: x["storage"][1]["fields"][0].update(key_words=["2"]))
    reject(lambda x: x["storage"][1].update(word="0x" + "0" * 63 + "2"))

    sample["at"].update(position="block_end")
    del sample["at"]["transaction_hash"]
    del sample["storage"][0]["fields"]
    snapshots.validate(json.dumps(sample).encode(), case)


def test_parallel_registrations_preserve_both_snapshots(dataset):
    wb = fixtures.wb
    folder = dataset.data / "test_cases/sample-1" / snapshots.DIRECTORY
    folder.mkdir()
    names = ["before-tx.json", "after-tx.json"]
    for name, position in zip(names, ["before_tx", "after_tx"], strict=True):
        data = json.loads(EXAMPLE.read_bytes())
        data["at"]["position"] = position
        wb.write_json(folder / name, data)
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(wb.register_storage_snapshot, "sample-1", name) for name in names]
        assert [job.result() for job in jobs] == [1, 1]
    manifest = wb.read_json(dataset.data / "manifest.json")
    assert manifest["registry_version"] == 3
    paths = {row["path"] for row in manifest["cases"][0]["assets"]}
    assert all((folder / name).relative_to(dataset.root).as_posix() in paths for name in names)


def test_register_and_read_back_execution_observation(dataset):
    wb = fixtures.wb
    manifest = dataset.data / "manifest.json"
    state = wb.read_json(manifest)
    case = state["cases"][0]
    directory = wb.case_directory(case)
    source = directory / "description/assets/transcript.txt"
    source.write_text("archived run\noperation accepted\n")
    digest = wb.sha256(source)
    case["assets"].append({"path": source.relative_to(dataset.root).as_posix(),
                           "sha256": digest, "bytes": source.stat().st_size})
    wb.write_json(manifest, state)
    record = {
        "schema_version": 2, "kind": "execution_observation",
        "at": {"chain_id": 1, "scope": "archived_reproduction"},
        "instances": {"caller": {"address": "0x" + "11" * 20}, "vault": {"address": "0x" + "22" * 20}},
        "observation": {"caller": "caller", "callee": "vault", "operation": "update", "outcome": "accepted"},
        "evidence": [{"path": "description/assets/transcript.txt", "sha256": digest,
                      "excerpt": {"start_line": 2, "end_line": 2, "text": "operation accepted"}}],
    }
    target = directory / snapshots.DIRECTORY / "observation-r1.json"
    target.parent.mkdir()
    def reject(mutate):
        invalid = copy.deepcopy(record)
        mutate(invalid)
        wb.write_json(target, invalid)
        with pytest.raises(wb.WorkbenchError):
            wb.register_storage_snapshot("sample-1", target.name, check_only=True)
    reject(lambda x: x.update(storage=[]))
    reject(lambda x: x["at"].update(position="before_tx"))
    reject(lambda x: x["observation"].update(caller="unknown"))
    reject(lambda x: x.update(evidence=[]))
    reject(lambda x: x["evidence"][0].update(path="../other.txt"))
    reject(lambda x: x["evidence"][0]["excerpt"].update(text="different result"))
    wb.write_json(target, record)
    assert wb.register_storage_snapshot("sample-1", target.name) == 1
    assert wb.validate_dataset() == []
    source.write_text("different archive\n")
    assert any("证据文件哈希不符" in error for error in wb.validate_dataset())
