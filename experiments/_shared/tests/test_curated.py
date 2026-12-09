"""Integrity, neutral-input and migration checks for the dataset manifest."""

import hashlib
import json
from pathlib import Path
import tarfile

import pytest

from src.detection import curated


ARCHIVE = Path(__file__).resolve().parents[3] / "misc/archives/datasets-before-flat-20261029.tar.gz"


def test_default_manifest_selects_current_cohort_only():
    registry = curated.load_registry()
    all_cases = curated.load_registry(statuses=None)

    dataset = registry.path.parent
    included = {case.name for case in (dataset / "test_cases").iterdir() if case.is_dir()}
    excluded = {case.name for case in (dataset / "excluded_cases").iterdir() if case.is_dir()}
    assert included.isdisjoint(excluded)
    selection = json.loads((dataset / "cohorts/current.json").read_bytes())
    cohort = json.loads((curated.ROOT / selection["cohort"]).read_bytes())
    expected = {alias.rsplit("/", 1)[0] for row in cohort["included"].values() for alias in row["findings"]}
    assert {case["case_id"] for case in registry.cases} == expected
    assert {case["case_id"] for case in curated.load_registry(registry.path).cases} == expected
    assert expected <= included
    assert {case["status"] for case in registry.cases} == {"classified"}
    assert {case["case_id"] for case in all_cases.cases} == included | excluded
    excluded_registry = curated.load_registry(statuses={"excluded"})
    assert {case["case_id"] for case in excluded_registry.cases} == excluded


def _write_manifest_fixture(root: Path):
    source_bytes = b"contract Safe {\n    function run() external {}\n}\n"
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    source_relative = "datasets/test_cases/example/buggy/Safe.sol"
    source_path = root / source_relative
    source_path.parent.mkdir(parents=True, exist_ok=True)
    source_path.write_bytes(source_bytes)
    case_json_path = root / "datasets/test_cases/example/description/case.json"
    case_json_path.parent.mkdir(parents=True, exist_ok=True)
    case_json_path.write_text(
        json.dumps({
            "case_id": "example",
            "title": "private title",
            "sources": [{"path": "../buggy/Safe.sol", "sha256": source_hash}],
            "source_records": {"classification": "private label"},
        }),
        encoding="utf-8",
    )
    html_path = case_json_path.with_name("index.html")
    html_path.write_text('<article data-case-id="example">private detail</article>\n', encoding="utf-8")
    no_source_case = root / "datasets/excluded_cases/no-source/description/case.json"
    no_source_case.parent.mkdir(parents=True, exist_ok=True)
    no_source_case.write_text(json.dumps({"case_id": "no-source", "sources": [], "source_records": {}}), encoding="utf-8")
    no_source_html = no_source_case.with_name("index.html")
    no_source_html.write_text('<article data-case-id="no-source"></article>\n', encoding="utf-8")

    cases = [
        {
            "case_id": "example", "dataset": "Code4rena", "audit": "Code4rena/example-audit",
            "ref": "H-1", "severity": "H", "status": "classified", "pattern_ids": ["private-pattern"],
            "ground_truth": {"summary": "private summary", "reason": "private reason"},
            "detail_ref": "datasets/test_cases/example/description/index.html",
            "metadata_path": "datasets/test_cases/example/description/case.json",
            "metadata_sha256": hashlib.sha256(case_json_path.read_bytes()).hexdigest(),
            "detail_path": "datasets/test_cases/example/description/index.html",
            "detail_sha256": hashlib.sha256(html_path.read_bytes()).hexdigest(),
            "source_files": [{
                "path": source_relative, "sha256": source_hash,
                "line_count": len(source_bytes.decode().splitlines()),
                "source_origin": "src/Safe.sol", "source_provenance": "dataset", "source_flags": [],
            }],
            "snippets": [{"source_path": source_relative, "sha256": source_hash, "start": 1, "end": 3}],
        },
        {
            "case_id": "no-source", "dataset": "DeFiHackLabsCVEs", "audit": "DeFiHackLabsCVEs/eth@0x1",
            "ref": "V-1", "severity": "—", "status": "excluded", "pattern_ids": [],
            "ground_truth": {"summary": "no source", "reason": "not a clean negative"},
            "detail_ref": "datasets/excluded_cases/no-source/description/index.html",
            "metadata_path": "datasets/excluded_cases/no-source/description/case.json",
            "metadata_sha256": hashlib.sha256(no_source_case.read_bytes()).hexdigest(),
            "detail_path": "datasets/excluded_cases/no-source/description/index.html",
            "detail_sha256": hashlib.sha256(no_source_html.read_bytes()).hexdigest(),
            "source_files": [], "snippets": [],
        },
    ]
    registry_path = root / "datasets/manifest.json"
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(json.dumps({
        "schema_version": 2, "registry_version": 2,
        "input_scope": curated.INPUT_SCOPE,
        "selection_policy": {"default_status": "test_cases", "default_count": 1},
        "cases": cases,
    }), encoding="utf-8")
    return registry_path, source_path, case_json_path, html_path


def test_manifest_builds_only_neutral_registered_solidity(tmp_path, monkeypatch):
    manifest_path, source_path, _, _ = _write_manifest_fixture(tmp_path)
    monkeypatch.setattr(curated, "ROOT", tmp_path)
    registry = curated.load_registry(manifest_path)
    all_cases = curated.load_registry(manifest_path, statuses=None)

    assert [case["case_id"] for case in registry.cases] == ["example"]
    assert len(all_cases.cases) == 2
    generated = registry.build_input("example")
    assert source_path.read_bytes().decode() in generated
    assert "example-audit" in generated
    for secret in ("private title", "private label", "private summary", "private reason", "private detail", "H-1"):
        assert secret not in generated
    with pytest.raises(ValueError, match="no registered source files"):
        all_cases.build_input("no-source")


def test_new_registry_revision_keeps_fixed_research_out_of_input(tmp_path, monkeypatch):
    manifest_path, _, metadata_path, _ = _write_manifest_fixture(tmp_path)
    monkeypatch.setattr(curated, "ROOT", tmp_path)
    original_input = curated.load_registry(manifest_path).build_input("example")
    metadata = json.loads(metadata_path.read_text())
    metadata["fixed_version"] = {"status": "verified", "summary": "private remediation evidence"}
    metadata_path.write_text(json.dumps(metadata))
    fixed_path = tmp_path / "datasets/test_cases/example/fixed/Safe.sol"
    fixed_path.parent.mkdir(parents=True)
    fixed_path.write_text("contract RemediationEvidence {}\n")
    manifest = json.loads(manifest_path.read_text())
    manifest["registry_version"] = 17
    manifest["cases"][0]["metadata_sha256"] = hashlib.sha256(metadata_path.read_bytes()).hexdigest()
    manifest["cases"][0]["fixed_source_files"] = [{"path": fixed_path.relative_to(tmp_path).as_posix(), "sha256": hashlib.sha256(fixed_path.read_bytes()).hexdigest()}]
    manifest_path.write_text(json.dumps(manifest))
    assert curated.load_registry(manifest_path).build_input("example") == original_input


def test_runtime_evidence_origin_keeps_solidity_filename_and_provenance_private(tmp_path, monkeypatch):
    manifest_path, _, _, _ = _write_manifest_fixture(tmp_path)
    monkeypatch.setattr(curated, "ROOT", tmp_path)
    original = curated.load_registry(manifest_path).build_input("example")
    manifest = json.loads(manifest_path.read_text())
    manifest["cases"][0]["source_files"][0].update(
        source_origin="private-review-evidence/runtime-binding.json",
        source_provenance="reconstructed", source_flags=["reconstructed"],
    )
    manifest_path.write_text(json.dumps(manifest))
    generated = curated.load_registry(manifest_path).build_input("example")
    assert generated == original
    assert "runtime-binding.json" not in generated
    assert "private-review-evidence" not in generated
    assert "reconstructed" not in generated


@pytest.mark.parametrize("version", [1, "3", None])
def test_manifest_rejects_invalid_registry_revision(tmp_path, monkeypatch, version):
    manifest_path, _, _, _ = _write_manifest_fixture(tmp_path)
    monkeypatch.setattr(curated, "ROOT", tmp_path)
    manifest = json.loads(manifest_path.read_text())
    manifest["registry_version"] = version
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(curated.CuratedIntegrityError, match="registry_version"):
        curated.load_registry(manifest_path)


@pytest.mark.parametrize("detail_file", ["case.json", "index.html"])
def test_manifest_rejects_tampered_metadata_or_html(tmp_path, monkeypatch, detail_file):
    manifest_path, _, case_json_path, html_path = _write_manifest_fixture(tmp_path)
    monkeypatch.setattr(curated, "ROOT", tmp_path)
    target = case_json_path if detail_file == "case.json" else html_path
    target.write_text(target.read_text() + "tampered\n", encoding="utf-8")
    with pytest.raises(curated.CuratedIntegrityError, match="hash mismatch"):
        curated.load_registry(manifest_path)


def test_manifest_rejects_tampered_source_and_unsafe_paths(tmp_path, monkeypatch):
    manifest_path, source_path, _, _ = _write_manifest_fixture(tmp_path)
    monkeypatch.setattr(curated, "ROOT", tmp_path)
    source_path.write_text("changed source\n", encoding="utf-8")
    with pytest.raises(curated.CuratedIntegrityError, match="source for example hash mismatch"):
        curated.load_registry(manifest_path)

    _write_manifest_fixture(tmp_path)
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["cases"][0]["source_files"][0]["path"] = "datasets/test_cases/example/buggy/../../../../outside.sol"
    manifest_path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(curated.CuratedIntegrityError, match="missing or escaped registered source"):
        curated.load_registry(manifest_path)


def _restore_scope_pruning_parent(active_root, manifest, case, old_source):
    """Reconstruct sealed source-replacement chains back to archived bytes."""
    matches = [s for s in case["source_files"] if s["source_origin"] == old_source["source_origin"]]
    assert len(matches) == 1, f"No unique source-origin binding: {case['case_id']}"
    target = matches[0]
    pruning_events = [e for e in manifest.get("source_scope_pruning_runs", [])
              if e["case_id"] == case["case_id"]
              and f"{case['directory']}/{e['source_path']}" == target["path"]]
    normalization_events = [e for e in manifest.get("source_normalization_runs", [])
              if e["case_id"] == case["case_id"]
              and f"{case['directory']}/{e['source_path']}" == target["path"]]
    events = pruning_events + normalization_events
    digest = old_source["sha256"]
    initial, previous_new, visited = None, None, set()
    while digest != target["sha256"]:
        assert digest not in visited, "Source-scope history contains a cycle"
        visited.add(digest)
        candidates = [e for e in events if e["old_sha256"] == digest]
        assert len(candidates) == 1, f"No unique authorized source replacement parent: {case['case_id']}"
        event = candidates[0]
        relative = Path(event["run"])
        assert not relative.is_absolute() and ".." not in relative.parts
        run = active_root / relative
        seal_bytes = (run / "integrity.json").read_bytes()
        registration = [e for e in manifest["evaluation_references"]["revisions"]
                        if e["run"] == event["run"] and e["case_id"] == case["case_id"]]
        assert len(registration) == 1
        assert hashlib.sha256(seal_bytes).hexdigest() == registration[0]["integrity_sha256"]
        for name, expected in json.loads(seal_bytes).items():
            path = Path(name)
            assert not path.is_absolute() and ".." not in path.parts
            saved = run / path
            assert not saved.is_symlink() and saved.resolve().is_relative_to(run.resolve())
            assert hashlib.sha256(saved.read_bytes()).hexdigest() == expected
        plan = json.loads((run / "plan.json").read_text())
        applied = json.loads((run / "applied.json").read_text())
        pruning = plan["policy_id"] in {"explicit-flattened-mock-sections-v1",
            "explicit-flattened-test-sections-v2", "explicit-flattened-test-sections-v3",
            "explicit-flattened-test-sections-v4"}
        normalization = plan["policy_id"] == "solidity-source-syntax-normalization-v1"
        assert pruning or normalization
        assert plan["user_decision"] and applied["user_decision"] == plan["user_decision"]
        assert applied["event"] == event
        assert plan["source_path"] == event["source_path"]
        assert plan["old_sha256"] == event["old_sha256"] == digest
        assert plan["sha256"] == event["sha256"]
        old = (run / "original.sol").read_bytes()
        new = (run / ("filtered.sol" if pruning else "normalized.sol")).read_bytes()
        assert hashlib.sha256(old).hexdigest() == digest
        assert hashlib.sha256(new).hexdigest() == event["sha256"]
        assert initial is None or old == previous_new
        source_path = target["path"]
        assert old == (run / "before" / source_path).read_bytes()
        assert new == (run / "after" / source_path).read_bytes()
        assert applied["before_sha256"][source_path] == hashlib.sha256(old).hexdigest()
        assert applied["after_sha256"][source_path] == hashlib.sha256(new).hexdigest()
        if pruning:
            lines, removed = old.splitlines(keepends=True), set()
            for section in plan["excluded_sections"]:
                start, end = section["start_line"], section["end_line"]
                raw = b"".join(lines[start - 1:end])
                assert raw.startswith(("// File " + section["original_path"] + "\n").encode())
                assert hashlib.sha256(raw).hexdigest() == section["sha256"]
                removed.update(range(start, end + 1))
            assert b"".join(line for i, line in enumerate(lines, 1) if i not in removed) == new
            compilation = json.loads((run / "compilation.json").read_text())
            assert compilation["status"] == "passed"
            assert compilation["old_source_sha256"] == hashlib.sha256(old).hexdigest()
            assert compilation["source_sha256"] == hashlib.sha256(new).hexdigest()
            assert compilation["retained_contract_abis_identical"] is True
            assert compilation["retained_executable_bytecode_identical"] is True
        else:
            transformed = old.decode("utf-8")
            for change in plan["transformations"]:
                assert transformed.count(change["old"]) == change["expected_count"]
                transformed = transformed.replace(change["old"], change["new"], change["expected_count"])
            assert transformed.encode("utf-8") == new
            assert len(old.splitlines()) == len(new.splitlines())
            compilation = json.loads((run / plan["compiler_proof"]).read_text())
            assert compilation["status"] == "passed"
            assert compilation["old_source_sha256"] == hashlib.sha256(old).hexdigest()
            assert compilation["source_sha256"] == hashlib.sha256(new).hexdigest()
            assert compilation["semantic_abi_identical"] is True
            assert compilation["bytecode_identical_claimed"] is False
        if initial is None:
            initial = old
        previous_new, digest = new, event["sha256"]
    assert initial is not None
    assert previous_new == (active_root / target["path"]).read_bytes()
    return initial, target


def _restore_relocated_poc_parent(active_root, manifest, case, old_source):
    events = [e for e in manifest.get("poc_relocation_runs", [])
              if e["case_id"] == case["case_id"] and e["sha256"] == old_source["sha256"]]
    assert len(events) == 1, f"No unique authorized PoC relocation: {case['case_id']}"
    event = events[0]
    relative = Path(event["run"])
    assert not relative.is_absolute() and ".." not in relative.parts
    run = active_root / relative
    seal_bytes = (run / "integrity.json").read_bytes()
    assert hashlib.sha256(seal_bytes).hexdigest() == event["integrity_sha256"]
    for name, digest in json.loads(seal_bytes)["files_sha256"].items():
        relative = Path(name)
        assert not relative.is_absolute() and ".." not in relative.parts
        assert hashlib.sha256((run / relative).read_bytes()).hexdigest() == digest
    plan = json.loads((run / "plan.json").read_text())
    applied = json.loads((run / "applied.json").read_text())
    assert plan["user_decision"] and applied["input_integrity_sha256"] == event["integrity_sha256"]
    assert applied["parent"] == plan["parent"]
    assert plan["sha256"] == applied["source_sha256"] == old_source["sha256"]
    origin = f"{case['directory']}/{event['source_path']}"
    target = f"{case['directory']}/{event['attachment_path']}"
    assert applied["relocated"] == {"from": origin, "to": target}
    assert not (active_root / origin).exists()
    assert not any(s["path"] == origin for s in case["source_files"])
    before_manifest = run / "before/datasets/manifest.json"
    assert hashlib.sha256(before_manifest.read_bytes()).hexdigest() == plan["parent"]["manifest_sha256"]
    parent_row = next(r for r in json.loads(before_manifest.read_text())["cases"] if r["case_id"] == case["case_id"])
    parent_source = next(s for s in parent_row["source_files"] if s["path"] == origin)
    assert (parent_source["sha256"], parent_source["source_origin"]) == (old_source["sha256"], old_source["source_origin"])
    old = (run / "before" / origin).read_bytes()
    assert hashlib.sha256(old).hexdigest() == old_source["sha256"]
    assert not (active_root / target).is_symlink()
    assert (active_root / target).read_bytes() == old
    assert applied["before_sha256"][origin] == applied["before_sha256"][target] == old_source["sha256"]
    # The attachment already existed, so the relocation need not rewrite it.
    assert (run / "before" / target).read_bytes() == old
    if target in applied["after_sha256"]:
        assert applied["after_sha256"][target] == old_source["sha256"]
    return old


def test_archived_v1_inputs_remain_reconstructible_after_registered_supplements(monkeypatch, tmp_path):
    if not ARCHIVE.is_file():
        pytest.skip("frozen pre-flat dataset archive is unavailable")
    legacy_root = tmp_path / "legacy"
    with tarfile.open(ARCHIVE, "r:gz") as archive:
        member = archive.getmember("datasets/curated/registry.v1.json")
        legacy_registry = json.load(archive.extractfile(member))
        for case in legacy_registry["cases"]:
            for source in case["source_files"]:
                relative = source["path"]
                target = legacy_root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                source_member = archive.getmember(relative)
                target.write_bytes(archive.extractfile(source_member).read())
    monkeypatch.setattr(curated, "ROOT", legacy_root)
    expected = {case["case_id"]: curated.build_case_input(case)
                for case in legacy_registry["cases"]}
    active_root = ARCHIVE.parents[2]
    monkeypatch.setattr(curated, "ROOT", active_root)
    active_registry = curated.load_registry(statuses=None)
    evaluation = curated.load_registry()
    evaluation_ids = {case["case_id"] for case in evaluation.cases}
    current = {case["case_id"]: case for case in active_registry.cases}
    manifest = json.loads(active_registry.path.read_text())
    supplemented = {event["case_id"] for event in manifest.get("source_supplement_runs", [])}
    reconstructed = {event["case_id"]: event for event in manifest.get("source_reconstruction_runs", [])}
    actual = {}
    historical_inputs = {}
    for old_case in legacy_registry["cases"]:
        case_id = old_case["case_id"]
        case = current[case_id]
        reconstruction = reconstructed.get(case_id)
        if reconstruction is not None:
            # Reconstruction is the one authorized exception to append-only
            # source hashes. Prove that the immutable transaction records and
            # before snapshot reproduce the exact archived source bytes.
            run_rel = Path(reconstruction["run"])
            assert not run_rel.is_absolute() and ".." not in run_rel.parts
            run = active_root / run_rel
            integrity_path = run / "integrity.json"
            integrity_bytes = integrity_path.read_bytes()
            assert hashlib.sha256(integrity_bytes).hexdigest() == reconstruction["integrity_sha256"]
            seal = json.loads(integrity_bytes)
            assert seal.get("schema_version") == 1
            for name, digest in seal["files_sha256"].items():
                relative = Path(name)
                assert not relative.is_absolute() and ".." not in relative.parts
                sealed_file = run / relative
                assert sealed_file.is_file()
                assert hashlib.sha256(sealed_file.read_bytes()).hexdigest() == digest
            plan = json.loads((run / "plan.json").read_text())
            applied = json.loads((run / "applied.json").read_text())
            assert applied["input_integrity_sha256"] == hashlib.sha256(integrity_bytes).hexdigest()
            assert applied["parent"] == plan["parent"]
            assert applied["event"]["event_type"] == "source_reconstruction"
            assert applied["event"]["case_id"] == case_id
            assert applied["event"]["run"] == reconstruction["run"]
            source_plan = plan["reconstructed_source"]
            assert source_plan["path"] == reconstruction["path"]
            assert source_plan["old_sha256"] == reconstruction["old_sha256"]
            assert source_plan["sha256"] == reconstruction["sha256"]
            assert plan["parent"]["source_path"] == reconstruction["path"]
            assert plan["parent"]["source_sha256"] == reconstruction["old_sha256"]
            assert seal["files_sha256"][source_plan["staged_path"]] == reconstruction["sha256"]
            assert applied["event"]["reconstructed_source"]["old_sha256"] == reconstruction["old_sha256"]
            assert applied["event"]["reconstructed_source"]["sha256"] == reconstruction["sha256"]
            assert applied["event"]["runtime_evidence"] == plan["runtime_evidence"]
            assert plan["runtime_evidence"]["sha256"] == reconstruction["runtime_evidence_sha256"]
            assert applied["event"]["user_decision"] == plan["user_decision"]

            before_manifest_path = run / "before/datasets/manifest.json"
            before_manifest_bytes = before_manifest_path.read_bytes()
            before_manifest = json.loads(before_manifest_bytes)
            assert hashlib.sha256(before_manifest_bytes).hexdigest() == plan["parent"]["manifest_sha256"]
            before_row = next(row for row in before_manifest["cases"] if row["case_id"] == case_id)
            old_relative = f"{before_row['directory']}/{reconstruction['path']}"
            current_relative = f"{case['directory']}/{reconstruction['path']}"
            archived_source = next(source for source in old_case["source_files"]
                                   if source["sha256"] == reconstruction["old_sha256"]
                                   and source["source_origin"] == next(
                                       candidate["source_origin"] for candidate in before_row["source_files"]
                                       if candidate["path"] == old_relative))
            old_registered = [source for source in before_row["source_files"]
                              if source["path"] == old_relative]
            assert len(old_registered) == 1
            assert (old_registered[0]["sha256"], old_registered[0]["source_origin"]) == (
                archived_source["sha256"], archived_source["source_origin"])
            before_source_path = run / "before" / old_relative
            old_bytes = before_source_path.read_bytes()
            assert hashlib.sha256(old_bytes).hexdigest() == archived_source["sha256"]
            assert archived_source["sha256"] == reconstruction["old_sha256"]
            current_replacement = [source for source in case["source_files"]
                                   if source["path"] == current_relative]
            assert len(current_replacement) == 1
            assert current_replacement[0]["sha256"] == reconstruction["sha256"]
            assert hashlib.sha256((active_root / current_relative).read_bytes()).hexdigest() == reconstruction["sha256"]
            assert applied.get("manifest_sha256") and len(applied["manifest_sha256"]) == 64
        else:
            old_bytes = None

        historical_sources = []
        preserved_current = []
        scope_changed = False
        for index, old_source in enumerate(old_case["source_files"], start=1):
            if (reconstruction is not None
                    and old_source["sha256"] == reconstruction["old_sha256"]
                    and old_source["source_origin"] == old_registered[0]["source_origin"]):
                source_bytes = old_bytes
            else:
                matches = [s for s in case["source_files"] if
                           (s["sha256"], s["source_origin"]) == (old_source["sha256"], old_source["source_origin"])]
                if not matches:
                    relocated = any(e["case_id"] == case_id and e["sha256"] == old_source["sha256"]
                                    for e in manifest.get("poc_relocation_runs", []))
                    if relocated:
                        source_bytes = _restore_relocated_poc_parent(active_root, manifest, case, old_source)
                    else:
                        source_bytes, replacement = _restore_scope_pruning_parent(active_root, manifest, case, old_source)
                        preserved_current.append(replacement)
                    scope_changed = True
                else:
                    assert len(matches) == 1, f"Archived source was duplicated: {case_id}"
                    preserved_current.append(matches[0])
                    source_bytes = (active_root / matches[0]["path"]).read_bytes()
            historical_path = (tmp_path / "historical-view" / "datasets" / "test_cases" / case_id
                               / "buggy" / f"history-{index:02d}" / Path(old_source["source_origin"]).name)
            historical_path.parent.mkdir(parents=True, exist_ok=True)
            historical_path.write_bytes(source_bytes)
            historical_relative = historical_path.relative_to(tmp_path / "historical-view").as_posix()
            historical_sources.append({**old_source, "path": historical_relative})
        additions = [s for s in case["source_files"] if s not in preserved_current]
        if additions:
            if reconstruction is not None:
                reconstructed_items = [source for source in additions
                                       if source["path"] == current_relative]
                assert len(reconstructed_items) == 1
                other_additions = [source for source in additions if source not in reconstructed_items]
            else:
                other_additions = additions
            if other_additions:
                assert case_id in supplemented
                for s in other_additions:
                    if s.get("source_provenance") == "sourcify":
                        records = []
                        for event in manifest["source_supplement_runs"]:
                            if event["case_id"] != case_id:
                                continue
                            run = active_root / event["run"]
                            plan = json.loads((run / "plan.json").read_bytes())
                            records.extend((run, event, item) for item in plan["sources"] if item["sha256"] == s["sha256"])
                        run, event, item = records[0]
                        assert len(records) == 1
                        seal = (run / "integrity.json").read_bytes()
                        assert hashlib.sha256(seal).hexdigest() == event["integrity_sha256"]
                        hashes = json.loads(seal)["files_sha256"]
                        for name in ("plan.json", item["verification_file"], item["historical_runtime_file"]):
                            assert hashlib.sha256((run/name).read_bytes()).hexdigest() == hashes[name]
                        archive = json.loads((run/item["verification_file"]).read_bytes())
                        historic = json.loads((run/item["historical_runtime_file"]).read_bytes())
                        assert historic["runtime"] == archive["runtimeBytecode"]["onchainBytecode"]
                        assert hashlib.sha256(bytes.fromhex(historic["runtime"][2:])).hexdigest() == s["historical_runtime_sha256"]
                        assert hashlib.sha256(archive["sources"][s["upstream_path"]]["content"].encode()).hexdigest() == s["sha256"]
                        assert s["source_origin"] == f"https://sourcify.dev/server/v2/contract/{archive['chainId']}/{archive['address']}"
                    else:
                        assert s.get("source_provenance") == "audit-repository"
                        assert len(s.get("commit", "")) == 40 and s["commit"] in s["source_origin"]
        historical_inputs[case_id] = {**old_case, "source_files": historical_sources}
        if case_id not in evaluation_ids:
            continue
        if reconstruction is not None:
            current_input = evaluation.build_input(case_id)
            assert current_input != expected[case_id]
            assert (active_root / current_relative).read_bytes().decode("utf-8") in current_input
        elif scope_changed:
            assert evaluation.build_input(case_id) != expected[case_id]
        elif not additions:
            assert evaluation.build_input(case_id) == expected[case_id]
    monkeypatch.setattr(curated, "ROOT", tmp_path / "historical-view")
    for case_id, case in historical_inputs.items():
        actual[case_id] = curated.build_case_input(case)
    assert set(actual) == set(expected)
    assert actual == expected
    assert len(actual) == 153
    for case in evaluation.cases:
        if not case["source_files"]:
            with pytest.raises(ValueError, match="no registered source files"):
                evaluation.build_input(case["case_id"])


def test_old_registry_does_not_import_current_bindings(tmp_path, monkeypatch):
    manifest_path, _, case_json, _ = _write_manifest_fixture(tmp_path)
    monkeypatch.setattr(curated, "ROOT", tmp_path)
    asset = case_json.parent / "assets/instance-bindings.json"
    asset.parent.mkdir()
    asset.write_text("invalid config from a later snapshot")
    assert curated.load_registry(manifest_path).instance_bindings("example") == {
        "schema_version": 1, "instances": {}, "bindings": [],
    }


def test_instance_lookup_requires_exact_declaring_unit_and_instance():
    field = dict(source_unit="buggy/base/Base.sol", declaring_contract="Base", name="peer")
    peer = dict(source_unit="buggy/Peer.sol", contract="Peer")
    config = {"instances": {"a": peer, "b": peer}, "bindings": [
        {"from_instance": "first", "field": field, "to_instance": "a"},
        {"from_instance": "second", "field": field, "to_instance": "b"},
    ]}
    assert curated.bound_receiver(config, "first", "buggy/base/Base.sol", "Base", "peer") == {"instance": "a", **peer}
    assert curated.bound_receiver(config, "second", "buggy/base/Base.sol", "Base", "peer") == {"instance": "b", **peer}
    assert curated.bound_receiver(config, "first", "buggy/other/Base.sol", "Base", "peer") is None
