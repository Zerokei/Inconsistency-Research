import importlib.util
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments" / "27-semantic-authorization-detector"
TOOLS = EXP / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def test_decision_schema_is_self_contained_and_reproducible():
    spec = importlib.util.spec_from_file_location("exp27_build_decision_schema", TOOLS / "build_decision_schema.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    before = (EXP / "schema/semantic-decision-wire-v1.schema.json").read_bytes() if (EXP / "schema/semantic-decision-wire-v1.schema.json").exists() else None
    schema = module.build()
    after = (EXP / "schema/semantic-decision-wire-v1.schema.json").read_bytes()
    if before is not None:
        assert before == after
    assert schema["properties"]["claims"]["items"]["required"]
    raw = json.dumps(schema)
    assert '"$ref": "#/$defs/source_ref"' in raw
    assert "authorization-claim-v1.schema.json" not in raw
    strict = module.build(strict_projection=True)
    assert "allOf" not in strict["properties"]["claims"]["items"]
    assert strict["properties"]["claims"]["items"]["properties"]["direction"]["enum"] == ["escape", "blocked", "none", "unknown"]
    strict_v12 = module.build(strict_projection_v12=True)
    raw_v12 = json.dumps(strict_v12)
    for keyword in module.UNSUPPORTED_STRICT_KEYWORDS:
        assert f'"{keyword}"' not in raw_v12
    assert strict_v12["properties"]["claims"]["items"]["required"]
