from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import tempfile

import pytest


EXP_DIR = Path(__file__).resolve().parents[1]
TOOLS = EXP_DIR / "tools"
sys.path.insert(0, str(TOOLS))


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


run_model = load_module("experiment46_run_model", TOOLS / "run_model.py")


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_frozen_cohort_and_evidence_gate():
    index = load(EXP_DIR / "results/input-index-v1.json")
    audit = load(EXP_DIR / "results/evidence-audit-v1.json")
    assert len(index["tasks"]) == 24
    assert sum(row["task_kind"] == "finding" for row in index["tasks"]) == 14
    assert sum(row["task_kind"] == "legal_control" for row in index["tasks"]) == 10
    assert audit["summary"]["passed"] == 24
    assert all(row["required_frames_covered"] for row in audit["tasks"])
    assert all(not row["uncovered_frame_source_windows"] for row in audit["tasks"])
    assert all(not row["oracle_claim_leaks"] for row in audit["tasks"])


def frame_names(case_id: str) -> set[str]:
    index = load(EXP_DIR / "results/input-index-v1.json")
    row = next(item for item in index["tasks"] if item["case_id"] == case_id)
    packet = load(Path.cwd() / row["input"]["path"])
    return {frame["name"] for frame in packet["relation"]["frames"]}


def test_cross_frame_closure_includes_decisive_paths():
    assert {
        "LiquidationDistributor.distribute(uint256,IMultiSourceLoan.Loan)",
        "LiquidationDistributor._handleTrancheExcess(address,IMultiSourceLoan.Tranche,address,uint256,uint256)",
        "LiquidationDistributor._handleLoanManagerCall(IMultiSourceLoan.Tranche,uint256)",
    } <= frame_names("gondi-h3")
    assert {
        "Bonding.bondToAccount(address,uint256)",
        "Bonding._bond(address,uint256)",
        "Bonding._addToBonded(address,uint256)",
        "Permissions._notSameBlock()",
    } <= frame_names("malt-m5")
    assert {
        "ERC20.transfer(address,uint256)",
        "P404Token._update(address,address,uint256)",
        "P404Token.transform(uint256)",
        "P404Token._erc721ToErc20(uint256)",
    } <= frame_names("dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report")


def test_run_config_is_j_only_and_tool_free():
    config = run_model.config()
    assert config["planned_main_tasks"] == 24
    assert config["allowed_tools"] == []
    assert {row["task_kind"] for row in config["execution_order"]} == {"finding", "legal_control"}
    assert all(row["attempt_id"].startswith("j-") for row in config["execution_order"])


def test_request_workspace_has_no_source_or_tool_surface():
    request_path = run_model.prepare_all()[0]
    request = load(request_path)
    assert request["arm"] == "J"
    assert request["allowed_tools"] == []
    with tempfile.TemporaryDirectory() as temp_name:
        names = run_model.materialize_workspace(request, Path(temp_name))
    assert names == ["instructions.md", "response.schema.json"]


def test_output_validation_rejects_citation_outside_packet():
    request_path = run_model.prepare_all()[0]
    request = load(request_path)
    parsed = {
        "schema_version": "j-only-authorization-output-v1",
        "task_id": request["task_id"],
        "verdict": "vulnerability_supported",
        "findings": [{
            "title": "x",
            "entrypoints": ["x"],
            "call_path": [],
            "principals": ["x"],
            "protected_object": "x",
            "effect": "x",
            "observed_authorization": "x",
            "required_authorization": "x",
            "violation": "x",
            "preconditions": [],
            "benign_boundary": "x",
            "source_refs": ["S1:L999999"],
            "confidence": "low",
        }],
        "review_summary": "x",
        "unresolved_evidence": [],
    }
    with pytest.raises(run_model.RunnerError, match="outside supplied evidence"):
        run_model.validate_output(request, parsed)

