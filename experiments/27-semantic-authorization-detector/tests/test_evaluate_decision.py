import importlib.util
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments" / "27-semantic-authorization-detector"
TOOLS = EXP / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def _load_module():
    spec = importlib.util.spec_from_file_location(
        "exp27_evaluate_decision", TOOLS / "evaluate_decision.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_decision_evaluation_closes_gt_accounting_and_fails_gate():
    result = _load_module().evaluate()
    summary = result["summary"]
    assert summary["projects_with_valid_decision_outputs"] == 6
    assert summary["selected_entries_reviewed"] == 106
    assert summary["candidate_violation_claims"] == 0
    assert (summary["tp"], summary["fn"], summary["unknown"]) == (0, 10, 0)
    assert summary["fn_at_triage"] == 1
    assert summary["fn_at_decision"] == 9
    assert summary["semantic_anchor_tp"] == 0
    assert summary["semantic_anchor_fn"] == 5
    assert summary["route_boundary_safe_abstentions"] == 1
    assert summary["legitimate_control_unsupported_claims"] == 0
    assert result["micro_acceptance_gate"]["decision"] == "fail"
    assert result["micro_acceptance_gate"]["enter_checkpoint"] is False


def test_decision_cost_ledger_keeps_failed_and_discarded_attempts():
    cost = _load_module().evaluate()["cost"]
    assert cost["cli_tasks"] == 18
    assert cost["model_turns_with_usage"] == 13
    assert cost["preturn_or_transport_failures_without_usage"] == 5
    assert cost["canonical_model_turns"] == 12
    assert cost["discarded_model_turns_with_usage"] == 1
    assert cost["canonical_usage"]["input_tokens"] == 2_336_821
    assert cost["all_attempt_usage"]["input_tokens"] == 2_675_690
