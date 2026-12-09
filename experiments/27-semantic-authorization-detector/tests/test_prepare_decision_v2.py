import importlib.util
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments" / "27-semantic-authorization-detector"
TOOLS = EXP / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def load_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, TOOLS / filename)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_v2_packets_are_deterministic_neutral_and_transport_safe():
    module = load_module("exp27_prepare_decision_v2", "prepare_decision_v2.py")
    first = module.prepare(replace=True)
    hashes = {item["opaque_project_id"]: item["sha256"] for item in first["inputs"]}
    second = module.prepare(replace=True)
    assert hashes == {
        item["opaque_project_id"]: item["sha256"] for item in second["inputs"]
    }
    assert second["totals"]["projects"] == 6
    assert second["totals"]["selected_entries"] == 113
    assert second["totals"]["caller_context_lane_entries"] == 7
    assert max(item["bytes"] for item in second["inputs"]) < 1_048_000
    for row in second["inputs"]:
        raw = (ROOT / row["path"]).read_text(encoding="utf-8")
        payload = json.loads(raw)
        assert '"case_id"' not in raw
        assert '"finding_id"' not in raw
        assert "datasets/test_cases/" not in raw
        assert payload["objective"].startswith("Generate broad, falsifiable")
        assert payload["output_contract"]["candidate_is_not_confirmed_vulnerability"] is True
        assert len(payload["entries"]) == payload["coverage_contract"]["selected_entry_count"]
        assert all(not item["comparison_neighbors"] for item in payload["traces"])


def test_v2_private_sufficiency_audit_passes_all_general_evidence_shapes():
    module = load_module("exp27_audit_evidence_v2", "audit_evidence_v2.py")
    result = module.audit()
    assert result["status"] == "pass"
    assert result["summary"] == {
        "projects": 6,
        "projects_below_transport_ceiling": 6,
        "projects_with_closed_source_refs": 6,
        "authorization_closure_checks_passed": 3,
        "caller_context_lane_passed": True,
        "relation_packet_passed": True,
        "authority_candidate_passed": True,
    }
