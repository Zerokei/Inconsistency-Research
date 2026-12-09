"""Regression checks for project-level resolution across pinned Foundry submodules."""
import json
from pathlib import Path
import shutil
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import foundry_project as project
from project_inputs import materialize

BUNDLE = project.ROOT / "datasets/scanner_inputs/r405/projects/pooltogether-july"

def test_cyclic_imports_with_different_transitive_pins():
    units = {}
    for profile, version in (("one", "v1"), ("two", "v2"), ("three", "v1")):
        units[(profile, "A")] = {"git":("shared", "A"), "edges":{"B":(profile,"B")}}
        units[(profile, "B")] = {"git":("shared", "B"), "edges":{"A":(profile,"A"), "C":(profile,"C")}}
        units[(profile, "C")] = {"git":(version, "C"), "edges":{}}
    grouped = project.group_imports(units)
    for name in ("A","B","C"):
        assert grouped["one",name] == grouped["three",name]
        assert grouped["one",name] != grouped["two",name]


def test_original_audit_scope_and_shared_import_identity(tmp_path):
    target = tmp_path / "audit"
    assert project.registered_input("formal-c4-pooltogether-july") == BUNDLE
    project.export(BUNDLE, target)
    scope = project.load_audit_scope(target / "scope.txt")
    _, files, config, _ = project.read_project(target / "project", target / "build.json", scope)
    by_name = {s["path"]: s for s in files}
    assert {p for p, s in by_name.items() if s["role"] == "production"} == set(scope["paths"])
    assert len(scope["paths"]) == 14 and len(files) == 70
    for source in ("claimer/src/Claimer.sol", "vault/src/Vault.sol"):
        routes = dict(project.imports(source, by_name[source]["text"], config["remappings"]))
        assert routes["v5-prize-pool/PrizePool.sol"] == "prize-pool/src/PrizePool.sol"
    assert by_name["claimer/lib/forge-std/src/console2.sol"]["role"] == "dependency"


def test_conflicting_import_evidence_aborts_export_and_allows_retry(tmp_path):
    copy = tmp_path / "bundle"
    shutil.copytree(BUNDLE, copy)
    descriptor = copy / "provenance.json"
    original = descriptor.read_bytes()
    meta = json.loads(original)
    meta["sources"]["vault/src/Vault.sol"]["imports"]["v5-prize-pool/PrizePool.sol"] = "vault/src/Vault.sol"
    descriptor.write_text(json.dumps(meta))
    target = tmp_path / "audit"
    with pytest.raises(ValueError, match="导入"):
        project.export(copy, target)
    assert not target.exists()
    descriptor.write_bytes(original)
    project.export(copy, target)
    with pytest.raises(FileExistsError):
        project.export(copy, target)


def test_single_source_version_header_and_embedded_mock():
    header = b"// OpenZeppelin Contracts (v4.9) (utils/Address.sol)\nlibrary Address {}"
    project.check_source("lib/openzeppelin/contracts/utils/Address.sol", header)
    with pytest.raises(ValueError, match="mock"):
        project.check_source("src/Token.sol", b"// File: contracts/mocks/Token.sol\ncontract Token {}")


def test_project_input_preserves_selected_deployment_and_scope(tmp_path):
    bundle = project.registered_input("formal-c4-pooltogether-august")
    state = (project.ROOT / "datasets/test_cases/pooltogether-draw-h2/description/assets/audit-fixtures"
             / "direct-integration-r1.json")
    exported = tmp_path / "audit"
    materialize(bundle, exported, state)
    assert (exported / "instance-state.json").read_bytes() == state.read_bytes()
    evidence = json.loads(state.read_bytes())["evidence"]["setup"]
    assert project.digest((exported / "project" / evidence["path"]).read_bytes()) == evidence["sha256"]
    scope = project.load_audit_scope(exported / "scope.txt")
    _, files, _, _ = project.read_project(exported / "project", exported / "build.json", scope)
    assert len(files) == 114 and sum(f["role"] == "production" for f in files) == 17
    assert evidence["path"] not in {f["path"] for f in files}
    materialize(bundle, exported, state)
    with pytest.raises(ValueError, match="已有的项目输入"):
        materialize(bundle, exported)
    with pytest.raises(ValueError, match="项目源码不符"):
        project.export(BUNDLE, tmp_path / "wrong-audit", instance_state=state)
    assert not (tmp_path / "wrong-audit").exists()


def test_deployment_proof_cannot_replace_registered_source(tmp_path):
    bundle = project.registered_input("formal-c4-pooltogether-august")
    state = {"schema": "scanner-instance-state/v1", "scenario": "local", "phase": "deployed",
             "sources": {}, "instances": {}, "facts": [], "evidence": {"setup": {
                 "kind": "normal_test", "path": "pt-v5-draw-auction/src/RngRelayAuction.sol", "sha256": "0" * 64}}}
    fixture = tmp_path / "state.json"
    fixture.write_text(json.dumps(state))
    with pytest.raises(ValueError, match="实例依据指纹不符"):
        project.export(bundle, tmp_path / "audit", instance_state=fixture)
    assert not (tmp_path / "audit").exists()
