import importlib.util
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments" / "27-semantic-authorization-detector"
TOOLS = EXP / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_prepare_module():
    spec = importlib.util.spec_from_file_location("exp27_prepare", TOOLS / "prepare.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_prepared_inputs_are_complete_and_neutral():
    prepare = load_prepare_module()
    index = prepare.prepare(replace=True)
    selection = load(EXP / "selection/micro-development-v1.json")
    assert index["totals"]["projects"] == 6
    assert len(index["inputs"]) == 6
    forbidden = {
        item["case_id"] for item in selection["case_bindings"]
    } | {
        "datasets/test_cases/",
        '"case_id"',
        '"finding_id"',
        '"ground_truth"',
        "governance_control",
        "ownership_consent",
        "issuance_credential",
        "trusted_source",
        "delegated_execution",
        "relation_only",
    }
    for row in index["inputs"]:
        payload = load(ROOT / row["input_path"])
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        assert not [value for value in forbidden if value in raw]
        entries = payload["candidate_queue"]
        required = payload["output_contract"]["required_entry_refs"]
        assert len(entries) == payload["metrics"]["canonical_entries"]
        assert [item["entry_ref"] for item in entries] == required
        effect_refs = {item["effect_ref"] for item in payload["effect_catalog"]}
        assert all(
            link["effect_ref"] in effect_refs
            for entry in entries
            for link in entry["reachable_effects"]
        )
        assert all(
            not source["virtual_path"].startswith("/")
            and "datasets/" not in source["virtual_path"]
            for source in payload["source_snapshot"]["sources"]
        )


def test_prepare_is_byte_stable():
    prepare = load_prepare_module()
    first = prepare.prepare(replace=True)
    first_bytes = {
        row["opaque_project_id"]: (ROOT / row["input_path"]).read_bytes()
        for row in first["inputs"]
    }
    second = prepare.prepare(replace=True)
    assert first == second
    assert first_bytes == {
        row["opaque_project_id"]: (ROOT / row["input_path"]).read_bytes()
        for row in second["inputs"]
    }

