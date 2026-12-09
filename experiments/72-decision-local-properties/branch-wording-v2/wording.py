"""Render the path condition a branch actually requires in a local-property question."""
from pathlib import Path
import re
import sys

PARENT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PARENT))
import run as benchmark
import shadow


def render_task(task):
    if task["family"] != "prefix":
        return task
    match = re.fullmatch(r"(if|else) \((.+)\)", task["branch"])
    if not match:
        raise ValueError("Expected the source guard and the selected arm")
    arm, guard = match.groups()
    taken = arm == "if"
    # A comparison with an integer literal can be rendered without a double
    # negative. For compound guards, keep the entire source condition intact.
    comparison = re.fullmatch(r"([A-Za-z_$][\w.$()\[\]]*)\s*(==|!=)\s*([0-9]+)", guard)
    if comparison:
        lhs, operator, rhs = comparison.groups()
        if not taken:
            operator = {"==": "!=", "!=": "=="}[operator]
        condition = f"{lhs} {operator} {rhs}"
    else:
        condition = f"({guard}) 为{'真' if taken else '假'}"
    old = f"在分支 {task['branch']} 下"
    if task["question"].count(old) != 1:
        raise ValueError("Cannot identify the branch wording unambiguously")
    return {**task, "guard": guard, "required_truth": taken, "branch": condition,
            "question": task["question"].replace(old, f"当 {condition} 时")}


def prepare():
    old = shadow.load(PARENT / "shadow-input.json")
    [original] = [t for t in old["tasks"] if t["family"] == "prefix" and t["branch"].startswith("else (")]
    revised = render_task(original)
    requests = []
    for row in old["requests"]:
        if row["id"] != original["fact_id"]:
            continue
        before = benchmark.make_request(original, row["order"])
        after = benchmark.make_request(revised, row["order"])
        assert benchmark.sha(benchmark.serialize(before)) == row["sha256"]
        for a, b in zip(before["questions"], after["questions"], strict=True):
            assert a["instructions"].replace(original["question"], revised["question"]) == b["instructions"]
            assert a["choices"] == b["choices"]
        assert before["model"] == after["model"] and before["input"] == after["input"]
        requests.append({**row, "sha256": benchmark.sha(benchmark.serialize(after)), "previous_sha256": row["sha256"]})
    assert len(requests) == 2
    result = {**{k: old[k] for k in ("scope_sha256", "staging_sha256", "capability_gate")},
              "candidate_keys_in_scope": original["static_candidate_keys"], "tasks": [revised], "requests": requests}
    path = Path(__file__).with_name("shadow-input.json")
    if path.exists() and shadow.load(path) != result:
        raise ValueError("Frozen request differs")
    benchmark.write_json(path, result)


if __name__ == "__main__":
    prepare()
