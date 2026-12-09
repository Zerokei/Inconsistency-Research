import importlib.util
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments" / "27-semantic-authorization-detector"
TOOLS = EXP / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def test_private_evidence_audit_identifies_general_packet_gaps():
    spec = importlib.util.spec_from_file_location(
        "exp27_audit_evidence", TOOLS / "audit_evidence.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    result = module.audit()
    summary = result["summary"]
    assert summary["authorization_target_checks"] == 3
    assert summary["authorization_targets_fully_closed"] == 0
    assert summary["relation_checks"] == 2
    assert summary["conditional_findings_reviewed"] == 4
    assert summary["conditional_findings_with_claims"] == 0
    assert summary["conditional_findings_with_deployment_or_lifecycle_uncertainty"] == 3
    assert summary["findings_lost_at_triage"] == 1
    assert summary["general_failure_modes"] == 4
    pool = next(
        item
        for item in result["relation_assembly_checks"]
        if item["case_id"] == "pooltogether-draw-h2"
    )
    assert pool["present_in_triage_input"] is True
    assert pool["present_in_decision_packet"] is False
