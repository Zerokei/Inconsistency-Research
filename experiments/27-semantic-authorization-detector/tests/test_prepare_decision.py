import importlib.util
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments" / "27-semantic-authorization-detector"
TOOLS = EXP / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def load_module():
    spec = importlib.util.spec_from_file_location("exp27_prepare_decision", TOOLS / "prepare_decision.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_decision_inputs_are_neutral_factorized_and_complete():
    module = load_module()
    index = module.prepare(replace=True)
    assert index["totals"]["projects"] == 6
    assert index["totals"]["selected_entries"] == 106
    for row in index["inputs"]:
        raw = (ROOT / row["path"]).read_text(encoding="utf-8")
        payload = json.loads(raw)
        assert '"case_id"' not in raw
        assert '"finding_id"' not in raw
        assert "datasets/test_cases/" not in raw
        assert len(payload["entries"]) == payload["coverage_contract"]["selected_entry_count"]
        assert len({item["entry_ref"] for item in payload["entries"]}) == len(payload["entries"])
        trace_refs = {item["trace_ref"] for item in payload["traces"]}
        assert all(set(item["trace_refs"]) <= trace_refs for item in payload["entries"])
        source_refs = {item["source_ref_id"] for item in payload["source_ref_catalog"]}
        assert all(item["source_ref_id"] in source_refs for item in payload["entries"])


def test_compatibility_projection_is_general_and_below_transport_limit():
    module = load_module()
    index = module.prepare_compat_v13(replace=True)
    assert index["totals"]["projects"] == 6
    assert max(item["bytes"] for item in index["inputs"]) < 1_048_000
    for row in index["inputs"]:
        payload = json.loads((ROOT / row["path"]).read_text(encoding="utf-8"))
        assert all(len(item["trace_refs"]) == 1 for item in payload["entries"])
        assert all("byte_start" not in item for item in payload["source_ref_catalog"])
