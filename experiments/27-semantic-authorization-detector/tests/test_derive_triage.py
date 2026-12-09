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
    spec = importlib.util.spec_from_file_location("exp27_derive_triage", TOOLS / "derive_triage.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_saved_triage_outputs_normalize_without_semantic_resampling():
    module = load_module()
    index = module.derive()
    assert index["totals"]["projects"] == 6
    assert index["totals"]["semantic_resamples"] == 0
    rows = {item["opaque_project_id"]: item for item in index["projects"]}
    assert rows["project27-1f8d093be98a4e030415"]["selected_entries"] == 24
    assert rows["project27-88ab0fa957bf5837721b"]["selected_entries"] == 16
    for row in rows.values():
        payload = json.loads((ROOT / row["path"]).read_text(encoding="utf-8"))
        assert len(payload["selected_entries"]) == row["selected_entries"]
        assert payload["normalization"]["semantic_resampling"] is False
