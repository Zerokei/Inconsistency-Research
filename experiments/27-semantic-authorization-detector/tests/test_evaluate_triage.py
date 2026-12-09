import importlib.util
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments" / "27-semantic-authorization-detector"
TOOLS = EXP / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def test_private_triage_evaluation_attributes_the_known_loss():
    spec = importlib.util.spec_from_file_location("exp27_evaluate_triage", TOOLS / "evaluate_triage.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    result = module.evaluate()
    assert result["summary"]["all_exposed_gt"] == 10
    assert result["summary"]["all_exposed_gt_retained"] == 9
    assert result["summary"]["semantic_anchors"] == 5
    assert result["summary"]["semantic_anchors_retained"] == 4
    lost = [item for item in result["finding_matrix"] if not item["retained_for_decision"]]
    assert [(item["case_id"], item["finding_id"]) for item in lost] == [("holograph-m1", "M-01")]
    assert result["summary"]["legitimate_controls_retained"] == 4
