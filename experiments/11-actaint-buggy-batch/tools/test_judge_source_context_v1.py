from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from judge_source_context_v1 import (
    REPOSITORY, SourceContextError, _tree_sha256, expand_sources, verify_source_contexts,
)


ROOT_ID = "root-0123456789abcdefabcd"
SAMPLE_ID = "sample-0123456789abcdefabcd"
CASE_ID = "sample-case"


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _write(path: Path, text: str) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = text.encode("utf-8")
    path.write_bytes(payload)
    return payload


def _fixture(tmp_path: Path, *, status: str = "success", attempt: str = "first_attempt"):
    root_dir = tmp_path / "runs" / "run-1" / "roots" / ROOT_ID
    mode = "detect" if status == "success" else "preflight"
    run_dir = root_dir / mode
    input_dir = run_dir / "input"
    entry = _write(input_dir / "src/Main.sol", 'import "@lib/Lib.sol";\ncontract Main is Lib {}\n')
    lib = _write(input_dir / "lib/Lib.sol", "contract Lib {}\n")
    unused = _write(input_dir / "test/Unused.sol", "contract Unused {}\n")
    tree_hash = _tree_sha256(input_dir)
    run = {
        "schema_version": 1, "mode": mode, "root_id": ROOT_ID, "sample_id": SAMPLE_ID,
        "entrypoint": "src/Main.sol", "entrypoint_sha256": _sha(entry),
        "source_tree_sha256": tree_hash, "compiler_version": "0.8.20",
        "remappings": ["@lib/=lib/"],
    }
    run_path = run_dir / "run.json"
    run_bytes = _write(run_path, json.dumps(run, sort_keys=True))
    ref = {"path": run_path.relative_to(tmp_path).as_posix(), "exists": True,
           "sha256": _sha(run_bytes), "bytes": len(run_bytes)}
    lineage_key = "detect_run" if status == "success" else "preflight_run"
    root_row = {"root_id": ROOT_ID, "sample_id": SAMPLE_ID,
                "selected_attempt": attempt, "status_class": status,
                "artifact_lineage": {lineage_key: ref}}
    artifacts = [{"path": ref["path"], "sha256": ref["sha256"], "bytes": ref["bytes"]}]
    artifacts.extend({"path": path.relative_to(tmp_path).as_posix(),
                      "sha256": _sha(path.read_bytes()), "bytes": path.stat().st_size}
                     for path in input_dir.rglob("*") if path.is_file())
    index = {"schema_version": 1, "roots": [root_row], "files": artifacts}
    primary = [{"path": "src/Main.sol", "sha256": _sha(entry), "text": entry.decode()}]
    bundle = {"case_id": CASE_ID, "sources": primary}
    source_map_case = {"case_id": CASE_ID, "opaque_alias": SAMPLE_ID, "sources": []}
    return bundle, source_map_case, index, tmp_path, input_dir, lib, unused


def _loader_for(tmp_path: Path, lineage: dict):
    def load(name: str) -> bytes:
        candidate = tmp_path / name
        if candidate.is_file():
            return candidate.read_bytes()
        return (REPOSITORY / name).read_bytes()
    return load


def test_expand_adds_only_mounted_import_closure_and_verifies_portably(tmp_path: Path):
    bundle, source_map, index, repo, input_dir, lib, unused = _fixture(tmp_path)
    expanded, lineage = expand_sources(bundle, source_map, index, repository_root=repo)

    assert [row["path"] for row in expanded] == [
        "src/Main.sol", f"contexts/{ROOT_ID}/lib/Lib.sol",
    ]
    root = lineage["selected_roots"][0]
    assert root["source_tree_sha256"] == _tree_sha256(input_dir)
    assert [row["original_relative_path"] for row in root["mounted_tree_files"]] == [
        "lib/Lib.sol", "src/Main.sol", "test/Unused.sol",
    ]
    assert root["unresolved_imports"] == []
    assert f"contexts/{ROOT_ID}/test/Unused.sol" not in {row["path"] for row in expanded}
    verify_source_contexts(bundle["sources"], expanded, lineage, _loader_for(repo, lineage))


def test_expands_retry_selected_root_and_uses_preflight_tree_for_no_candidates(tmp_path: Path):
    bundle, source_map, index, repo, *_ = _fixture(tmp_path, status="no_candidates", attempt="retry_attempt")
    merged_attempt = {
        "first_attempt": {"status_class": "failure"},
        "retry_attempt": {"status_class": "no_candidates", "artifact_lineage": index["roots"][0]["artifact_lineage"]},
        "final_status_class": "no_candidates",
    }
    index["roots"] = [{"root_id": ROOT_ID, "sample_id": SAMPLE_ID, **merged_attempt}]
    expanded, lineage = expand_sources(bundle, source_map, index, repository_root=repo)
    assert lineage["selected_roots"][0]["selected_attempt"] == "retry_attempt"
    assert len(expanded) == 2
    verify_source_contexts(bundle["sources"], expanded, lineage, _loader_for(repo, lineage))


def test_unresolved_import_is_recorded_without_fetching_or_inventing_source(tmp_path: Path):
    bundle, source_map, index, repo, input_dir, *_ = _fixture(tmp_path)
    main = input_dir / "src/Main.sol"
    main.write_text('import "@missing/Secret.sol";\ncontract Main {}\n', encoding="utf-8")
    run_path = input_dir.parent / "run.json"
    run = json.loads(run_path.read_text())
    run["entrypoint_sha256"] = _sha(main.read_bytes())
    run["source_tree_sha256"] = _tree_sha256(input_dir)
    run_bytes = json.dumps(run, sort_keys=True).encode()
    run_path.write_bytes(run_bytes)
    ref = index["roots"][0]["artifact_lineage"]["detect_run"]
    ref.update(sha256=_sha(run_bytes), bytes=len(run_bytes))
    for row in index["files"]:
        if row["path"] == ref["path"]:
            row.update(sha256=_sha(run_bytes), bytes=len(run_bytes))
        elif row["path"].endswith("/src/Main.sol"):
            row.update(sha256=_sha(main.read_bytes()), bytes=main.stat().st_size)
    bundle["sources"][0] = {"path": "src/Main.sol", "sha256": _sha(main.read_bytes()),
                            "text": main.read_text()}

    expanded, lineage = expand_sources(bundle, source_map, index, repository_root=repo)
    assert len(expanded) == 1
    assert lineage["selected_roots"][0]["unresolved_imports"] == [{
        "importer": "src/Main.sol", "specifier": "@missing/Secret.sol",
        "resolved_path": "@missing/Secret.sol", "reason": "not_mounted",
    }]
    verify_source_contexts(bundle["sources"], expanded, lineage, _loader_for(repo, lineage))


def test_incomplete_selected_root_and_tampered_input_are_rejected(tmp_path: Path):
    bundle, source_map, index, repo, input_dir, *_ = _fixture(tmp_path)
    index["roots"][0]["status_class"] = "failure"
    with pytest.raises(SourceContextError, match="incomplete"):
        expand_sources(bundle, source_map, index, repository_root=repo)

    bundle, source_map, index, repo, input_dir, *_ = _fixture(tmp_path / "tamper")
    expanded, lineage = expand_sources(bundle, source_map, index, repository_root=repo)
    (input_dir / "lib/Lib.sol").write_text("contract Changed {}\n", encoding="utf-8")
    with pytest.raises(SourceContextError, match="tree hash mismatch"):
        expand_sources(bundle, source_map, index, repository_root=repo)
    with pytest.raises(SourceContextError):
        verify_source_contexts(bundle["sources"], expanded, lineage, _loader_for(repo, lineage))

