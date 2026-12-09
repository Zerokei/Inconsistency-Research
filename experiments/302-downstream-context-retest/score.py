"""Recheck the archived model decisions and recount the original target-root gap."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_bytes())


def source_lines(receipt, answer, evidence):
    task = json.loads(receipt["request"]["input"])
    documents = {d["file"]: d["lines"] for d in task["documents"]}
    mapped = {r["path"]: r for r in task["document_line_map"]}
    rows = []
    for fact in evidence:
        source = mapped[fact["path"]]
        line = source["first_line"] + fact["line"] - 1
        assert any(s.startswith(f"{line} ") and fact["text"] in s for s in documents[source["file"]])
        rows.append(dict(source=fact["path"], line=fact["line"], document_line=line, cited=line in answer["source_lines"]))
    return rows


def recount():
    plan = read(HERE / "manifest.json")
    judgments = read(HERE / "adjudications.json")
    active = set(read(ROOT / plan["cohort"])["included"])
    old = read(HERE.parent / "294-target-candidate-review/scores.json")["roots"]
    later = read(HERE.parent / "299-recovered-candidate-review/results.json")
    targets = {k for k, v in later["roots"].items() if v["original_target_gap"]}
    retained = active & (old.keys() | targets | set(later["summary"]["original_roots_without_review"]))
    previous = {k for k in retained if old.get(k, {}).get("hit") or later["roots"].get(k, {}).get("hit")}

    matched = set()
    rows = {}
    requests = Counter()
    for candidate in plan["candidates"]:
        family, root = candidate["detector"], candidate["root"]
        judgment = judgments[family]
        outcome_file = HERE / "outcomes" / (family + ".json")
        result = read(outcome_file)
        assert root in retained - previous and root == result["root"] == judgment["root"]
        assert candidate["finding"] in {row["finding"] for row in old[root]["reference"]}
        old_review, = [row for row in old[root]["candidates"] if row["detector"] == family]
        if judgment["same_root"]:
            assert result["status"] == "confirmed"
            matched.add(root)
        steps = []
        evidence = []
        for step in result["stages"]:
            wire = step["request_sha256"]
            assert wire == candidate["requests"][step["stage"]]
            journal = read(HERE / "requests" / (wire + ".json"))
            path = HERE / "receipts" / step["cache_key"] / (wire + ".json")
            assert journal["sha256"] == sha256(path.read_bytes()).hexdigest()
            requests[(step["stage"], journal["origin"] == "live")] += 1
            steps.append(dict(stage=step["stage"], choice=step.get("choice"), receipt=str(path.relative_to(HERE)),
                              receipt_sha256=journal["sha256"]))
            if step["stage"] == "taint":
                evidence = source_lines(read(path), result["answer"], judgment["evidence"])
        rows[family] = dict(root=root, finding=candidate["finding"], prior_status=old_review["status"], status=result["status"],
                            same_root=judgment["same_root"], basis=judgment["basis"], stages=steps,
                            outcome_sha256=sha256(outcome_file.read_bytes()).hexdigest(), evidence_in_request=evidence)
    assert len(retained) == 27 and len(previous) == 21 and set(rows) == set(judgments)
    recovered = previous | matched
    return dict(registry_version=plan["registry_version"], scanner=plan["scanner_version"], roots=rows,
                requests={s: dict(new=requests[s, True], reused=requests[s, False]) for s in ("decider", "taint")},
                gap=dict(retained=len(retained), before=len(previous), after=len(recovered), remaining=sorted(retained - recovered)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help="首次写入计分结果")
    args = parser.parse_args()
    subprocess.run([sys.executable, str(HERE / "run.py"), "--verify"], check=True)
    scores = recount()
    path = HERE / "results.json"
    if args.record and not path.exists():
        with path.open("x", encoding="utf-8") as target:
            target.write(json.dumps(scores, ensure_ascii=False, indent=2) + "\n")
    else:
        assert read(path) == scores
    if args.record:
        from prepare import save
        save(HERE / "checkpoint.json", dict(stage="root_review_complete", candidates=len(scores["roots"]),
             reviewed=len(scores["roots"]), same_root=sum(r["same_root"] for r in scores["roots"].values()),
             requests=scores["requests"], gap=scores["gap"]))
    print(json.dumps(scores["gap"], ensure_ascii=False))
