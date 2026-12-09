from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/50-taint-evidence-query-closure"
TOOLS = EXP / "tools"
sys.path.insert(0, str(TOOLS))

from common50 import load_json, sha256_file  # noqa: E402
from evidence_index import resolve_frames  # noqa: E402
from query_evidence_v1_1 import principal_audit  # noqa: E402
from query_evidence_v1_2 import enhanced_principal_audit  # noqa: E402
from query_evidence_v1_3 import closed_principal_audit  # noqa: E402
from run_model_v1_2 import _merged_intervals  # noqa: E402
from run_model_v1_4 import _ref_allowed_with_blank_gaps  # noqa: E402
from run_model_v1_5 import normalize_array_citations  # noqa: E402


def task(parent_task_id: str) -> tuple[dict, dict, dict]:
    opaque = next(row for row in load_json(EXP / "config/opaque-map-v1.json")["rows"] if row["parent_task_id"] == parent_task_id)
    row = next(row for row in load_json(EXP / "results/input-index-v1.json")["tasks"] if row["task_id"] == opaque["task_id"])
    ir = load_json(ROOT / row["project"]["ir"]["path"])
    index = load_json(ROOT / row["project"]["evidence_index"]["path"])
    return row, ir, index


def test_zero_model_gates_pass() -> None:
    assert load_json(EXP / "results/input-audit-v1.json")["status"] == "pass"
    audit = load_json(EXP / "results/evidence-obligation-audit-v1.json")
    assert audit["status"] == "pass"
    assert audit["summary"]["tasks_passed"] == 17
    assert audit["summary"]["obligations_passed"] == 23
    assert audit["summary"]["source_resolvable_tasks"] == 9


def test_graph_uses_frame_ids_and_preserves_duplicate_candidates() -> None:
    _, ir, _ = task("aclosure47-151e2cf248fc2901")
    resolved = resolve_frames(ir, "RootBridgeAgent.lzReceiveNonBlocking(address,uint16,bytes,bytes)")
    assert resolved["status"] == "ambiguous"
    assert len(resolved["matches"]) >= 2
    assert len({frame["id"] for frame in resolved["matches"]}) == len(resolved["matches"])


def test_runtime_external_binding_is_not_claimed_exact() -> None:
    _, ir, index = task("aclosure47-b2cae27628802701")
    frame = next(frame for frame in ir["frames"] if frame["name"] == "Configurator.onlyRole(bytes32)")
    edges = [edge for edge in index["edges"] if edge["caller_frame_id"] == frame["id"] and "checkOnlyRole" in str(edge.get("target"))]
    assert len(edges) == 1
    assert edges[0]["resolution_status"] == "ambiguous"
    assert edges[0]["evidence_ceiling"] == "requires_deployment"
    assert edges[0]["callee_candidates"]


def test_source_helpers_and_full_state_writers_are_indexed() -> None:
    _, ethena_ir, _ = task("aclosure47-b2474b79ad13df4d")
    assert resolve_frames(ethena_ir, "ERC20._spendAllowance(address,address,uint256)")["status"] == "resolved"
    assert resolve_frames(ethena_ir, "StakedUSDe._beforeTokenTransfer(address,address,uint256)")["status"] == "resolved"

    _, maia_ir, maia_index = task("aclosure47-903ee23fa04a74bf")
    by_id = {frame["id"]: frame for frame in maia_ir["frames"]}
    state = next(value for value in maia_index["states"] if value["name"] == "isPortStrategy")
    writers = {by_id[frame_id]["name"] for frame_id in state["writer_function_refs"]}
    assert "BranchPort.addPortStrategy(address,address,uint256)" in writers


def test_missing_dependency_is_explicit_not_fabricated() -> None:
    _, _, gondi = task("aclosure47-87489e420f2c5203")
    edge = next(edge for edge in gondi["edges"] if "loanLiquidation" in str(edge.get("target")))
    assert edge["resolution_status"] == "unavailable"
    assert edge["evidence_ceiling"] == "requires_dependency_source"
    assert edge["callee_candidates"] == []


def test_model_visible_packets_do_not_contain_evaluator_identity() -> None:
    index = load_json(EXP / "results/input-index-v1.json")
    opaque = load_json(EXP / "config/opaque-map-v1.json")
    identities = {row["task_id"]: row for row in opaque["rows"]}
    for row in index["tasks"]:
        packet = (ROOT / row["input"]["path"]).read_text(encoding="utf-8")
        identity = identities[row["task_id"]]
        assert identity["case_id"] not in packet
        if identity.get("control_id"):
            assert identity["control_id"] not in packet
        parsed = json.loads(packet)
        assert "case_id" not in parsed
        assert "expected_verdict" not in parsed


def test_materialized_project_hashes_match_index() -> None:
    index = load_json(EXP / "results/input-index-v1.json")
    for project in index["projects"]:
        assert sha256_file(ROOT / project["ir"]["path"]) == project["ir"]["sha256"]
        assert sha256_file(ROOT / project["evidence_index"]["path"]) == project["evidence_index"]["sha256"]
        assert sha256_file(ROOT / project["source_map"]["path"]) == project["source_map"]["sha256"]


def test_v2_2_separates_candidates_from_confirmed_findings() -> None:
    schema = load_json(EXP / "schema/taint-output-v2.2.schema.json")
    assert "candidate_assessments" in schema["required"]
    assert "findings" in schema["required"]
    dispositions = schema["properties"]["candidate_assessments"]["items"]["properties"]["disposition"]["enum"]
    assert dispositions == [
        "vulnerability_supported",
        "mechanism_supported_verdict_unresolved",
        "refuted",
        "unresolved",
    ]


def test_v2_2_citation_visibility_uses_contiguous_union() -> None:
    assert _merged_intervals([(294, 300), (299, 305), (319, 325), (304, 310), (309, 315), (314, 320)]) == [(294, 325)]
    assert _merged_intervals([(10, 20), (22, 30)]) == [(10, 20), (22, 30)]


def test_principal_audit_recovers_cross_frame_guard_effect_keys() -> None:
    _, ir, index = task("aclosure47-a72dee499261470c")
    result = principal_audit(ir, index, ["Bonding.bondToAccount(address,uint256)"], 4, True, 500)
    assert any(
        value["guard_source_ref"] == "S1:L1617-L1620"
        and value["guard_principals"] == ["msg.sender"]
        and value["effect_source_ref"] == "S1:L1873"
        and value["effect_principals"] == ["account"]
        for value in result["principal_set_differences"]
    )


def test_principal_audit_preserves_external_formal_roles() -> None:
    _, ir, index = task("aclosure47-7eb5ab9239585570")
    result = principal_audit(ir, index, ["NukeFund.nuke(uint256)"], 2, True, 500)
    assert any(
        value["target"] == "IERC721.isApprovedForAll(address,address)"
        and value["formal"] == "owner"
        and value["root_actual"] == "msg.sender"
        for value in result["role_bindings"]
    )


def test_enhanced_principal_audit_builds_cross_entry_sequence() -> None:
    _, ir, index = task("aclosure47-a72dee499261470c")
    result = enhanced_principal_audit(
        ir,
        index,
        ["Bonding.bondToAccount(address,uint256)", "Bonding.unbond(uint256)"],
        12,
        True,
        500,
    )
    assert any(
        value["first_entry"] == "Bonding.bondToAccount(address,uint256)"
        and value["first_guard_source_ref"] == "S1:L1617-L1620"
        and value["first_effect_principals"] == ["account"]
        and value["second_entry"] == "Bonding.unbond(uint256)"
        and value["second_guard_principals"] == ["msg.sender"]
        for value in result["symbolic_sequences"]
    )


def test_enhanced_principal_audit_reports_role_aliases() -> None:
    _, ir, index = task("aclosure47-7eb5ab9239585570")
    result = enhanced_principal_audit(ir, index, ["NukeFund.nuke(uint256)"], 2, True, 500)
    assert any(
        value["root_actual"] == "msg.sender" and value["formal_roles"] == ["owner", "spender"]
        for value in result["role_aliases"]
    )


def test_blank_only_citation_gap_is_visible_but_code_gap_is_not() -> None:
    row, _, _ = task("aclosure47-b2474b79ad13df4d")
    request = {"project": row["project"]}
    line_counts = {value["id"]: value["line_count"] for value in row["project"]["sources"]}
    assert _ref_allowed_with_blank_gaps(request, "S1:L3487-L3499", line_counts, {"S1": [(3487, 3490), (3492, 3499)]})
    assert not _ref_allowed_with_blank_gaps(request, "S1:L3487-L3499", line_counts, {"S1": [(3487, 3490), (3493, 3499)]})


def test_closed_principal_audit_attaches_shared_state_writes() -> None:
    _, ir, index = task("aclosure47-a72dee499261470c")
    result = closed_principal_audit(
        ir,
        index,
        ["Bonding.bondToAccount(address,uint256)", "Bonding.unbond(uint256)"],
        12,
        True,
        500,
    )
    sequence = next(
        value for value in result["symbolic_sequences"]
        if value["first_entry"] == "Bonding.bondToAccount(address,uint256)"
        and value["second_entry"] == "Bonding.unbond(uint256)"
        and value["first_effect_principals"] == ["account"]
    )
    shared = {value["state"] for value in sequence["shared_state_writes"]}
    assert {"epochState", "userState"}.issubset(shared)


def test_closed_principal_audit_attaches_role_separation_witness() -> None:
    _, ir, index = task("aclosure47-7eb5ab9239585570")
    result = closed_principal_audit(ir, index, ["NukeFund.nuke(uint256)"], 4, True, 500)
    alias = next(
        value for value in result["role_aliases"]
        if value["root_actual"] == "msg.sender"
        and {"owner", "spender"}.issubset(value["formal_roles"])
    )
    assert alias["role_separation_witness"]
    assert "S1:L1980" in alias["supporting_source_refs"]


def test_v1_5_normalizes_only_optional_array_citations() -> None:
    request_path = next((EXP / "requests/smoke-v1.4").glob("*d9f9044057de059a*.json"))
    request = load_json(request_path)
    packet_path = next(
        row["input"]["path"]
        for row in load_json(EXP / "results/input-index-v1.json")["tasks"]
        if row["task_id"] == request["task_id"]
    )
    packet = load_json(ROOT / packet_path)
    window = packet["focused_relation"]["source_windows"][0]
    supported = (
        f"{window['source_id']}:L{window['start']}"
        if window["start"] == window["end"]
        else f"{window['source_id']}:L{window['start']}-L{window['end']}"
    )
    parsed = {
        "evidence_obligations": [{"source_refs": [supported, "S999:L1"]}],
        "candidate_assessments": [{"source_refs": [supported, "not-an-anchor"]}],
        "findings": [],
    }
    normalizations = normalize_array_citations(request, parsed, [])
    assert len(normalizations) == 2
    assert parsed["evidence_obligations"][0]["source_refs"] == [supported]
    assert parsed["candidate_assessments"][0]["source_refs"] == [supported]


def test_final_manifest_bindings_and_counting_identity() -> None:
    manifest = load_json(EXP / "manifest.json")
    for binding in manifest["bindings"].values():
        assert sha256_file(ROOT / binding["path"]) == binding["sha256"]
    adjudication = load_json(EXP / "evaluation/adjudication-v1.json")
    findings = adjudication["finding_summary"]
    assert findings["strict_tp"] + findings["strict_fn"] == findings["total"] == 8
    assert adjudication["control_summary"]["stable_control_total"] == 10

