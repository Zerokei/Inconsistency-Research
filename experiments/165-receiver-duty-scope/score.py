"""Evaluate frozen outputs, including the same-response ablation, independently of inference."""
import json
import sys
from pathlib import Path
from runpy import run_path

HERE = Path(__file__).resolve().parent
evaluate = run_path(str(HERE.parent / "163-receiver-normal-tests/score.py"))["evaluate"]


def score(directory):
    decisions = json.loads((directory / "decisions.json").read_bytes())
    labels = json.loads((directory / "adjudications.json").read_bytes())
    return {
        key: evaluate([{**row, "actions": row[key]} for row in decisions], labels)
        for key in ("actions", "unguarded")
    }


if __name__ == "__main__":
    directory = Path(sys.argv[1]) if len(sys.argv) == 2 else HERE
    print(json.dumps(score(directory), ensure_ascii=False, indent=2))
