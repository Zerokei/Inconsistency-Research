from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parents[1]


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_compact_wire_expands_to_canonical_v1():
    wire = load("ac14_test_wire", HERE / "tools" / "wire_schema.py")
    sources = {"A.sol": "contract A {\nfunction x() external {}\n}"}
    reviewed = [{"file": "A.sol", "sha256": "0" * 64, "scope_role": "audit_target"}]
    value = {
        "wire_version": "authorization-path-recovery-wire-v3",
        "status": "completed",
        "evidence_catalog": [{"evidence_id": "E1", "file": "A.sol", "start_line": 2, "end_line": 2}],
        "claims": [{
            "claim_id": "C1", "direction": "escape", "entry_frame_ids": ["F1"],
            "principals": [
                {"principal_id": "P1", "role": "caller", "address_expression": "msg.sender", "binding": "direct caller", "source_ref_ids": ["E1"]},
                {"principal_id": "P2", "role": "authority_holder", "address_expression": "owner", "binding": "expected authority", "source_ref_ids": []},
            ],
            "protected_object": {"object_id": "O1", "object_kind": "state", "description": "state", "owner_or_controller": "owner", "source_ref_ids": ["E1"]},
            "effect": {"effect_id": "X1", "operation": "write", "target": "state", "before": "old", "after": "new", "source_ref_ids": ["E1"]},
            "call_trace": [{
                "frame_id": "F1", "order": 7, "path_id": "observed", "path_order": 1,
                "trace_role": "observed_path", "contract": "A", "function": "x",
                "call_kind": "external_entry", "caller_expression": "msg.sender",
                "callee_expression": "A", "argument_bindings": [], "guards": [], "source_ref_ids": ["E1"],
            }],
            "expected_authorization": {"authorized_principal_ids": ["P2"], "authority_basis": "owner policy", "relation": "owner only", "enforced_at_frames": [], "evidence_kind": "inferred_policy", "source_ref_ids": []},
            "observed_authorization": {"authorized_principal_ids": ["P1"], "authority_basis": "public entry", "relation": "any caller", "enforced_at_frames": ["F1"], "evidence_kind": "source_fact", "source_ref_ids": ["E1"]},
            "violation_kind": "missing_guard", "violation_difference": "owner guard absent",
            "preconditions": [],
            "call_context": {"transaction_boundary": "single_transaction", "msg_sender_evolution": ["caller -> A"], "effective_subject_evolution": ["caller"], "value_and_data_flow": []},
            "benign_boundary": {"scenario": "owner calls", "why_benign_or_nearest_safe_neighbor": "owner is authorized", "distinguishing_conditions": ["msg.sender == owner"], "source_ref_ids": []},
            "evidence_ceiling": "source_confirmable", "source_ref_ids": ["E1"],
            "assumptions": [], "uncertainties": [], "missing_evidence": [],
        }],
        "unresolved_boundaries": [],
        "coverage_summary": "complete",
    }
    result = wire.normalize(value, sources, reviewed)
    assert result["interface_version"] == "authorization-path-v1"
    assert result["reviewed_sources"] == reviewed
    assert result["claims"][0]["entrypoints"][0]["file"] == "A.sol"
    assert result["claims"][0]["call_trace"][0]["effects"] == ["X1"]
    assert result["claims"][0]["source_refs"][0]["quote"] == "function x() external {}"
    assert result["claims"][0]["violation"]["expected_relation"] == "owner only"
