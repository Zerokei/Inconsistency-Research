"""Run the unchanged source-review protocol from experiment 181 on augmented packets."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "181-business-config-e2e"))
import e2e
import score_business

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in {"freeze", "run", "verify", "freeze-score", "score"}:
        raise SystemExit("Expected freeze, run, verify, freeze-score, or score")
    action = sys.argv[1]
    if action in {"score", "freeze-score"}:
        score_business.HERE = HERE
        score_business.main(action == "freeze-score")
    else:
        e2e.HERE = HERE
        e2e.main(action)
