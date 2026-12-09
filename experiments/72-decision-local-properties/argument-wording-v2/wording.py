"""Freeze the argument-position wording control for the second Yield question."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent
sys.path.insert(0, str(PARENT))
import run as benchmark


ARGUMENT_ORDER = (
    "只对指定调用最外层的实参编号，从左到右、从 1 开始。"
    "例如 demo(x, y, z) 中，第 1 个实参是 x，第 2 个是 y，第 3 个是 z。"
)


def argument_source_question(local_line: int, callee: str, position_from_one: int) -> str:
    if local_line < 1 or position_from_one < 1:
        raise ValueError("Source lines and argument positions start at 1")
    return (
        f"{ARGUMENT_ORDER}\n"
        f"在源码 L{local_line} 处，调用表达式 {callee} 第 {position_from_one} 个实参 的直接值来源是哪一个？"
    )


def prepare():
    original_bytes = (PARENT / "shadow-input.json").read_bytes()
    original_plan = json.loads(original_bytes)
    manifest = json.loads((PARENT / "manifest.json").read_bytes())
    [original] = [
        task for task in original_plan["tasks"]
        if task["property"] == "调用表达式 PoolAddresses 的第 2 个实参"
    ]
    local_line = original["observed_line"] - original["start_line"] + 1
    question = argument_source_question(local_line, "PoolAddresses", 2)
    if question != ARGUMENT_ORDER + "\n" + original["question"]:
        raise ValueError("The convention must be the only wording change")
    revised = {**original, "question": question}

    requests = []
    for row in original_plan["requests"]:
        if row["id"] != original["fact_id"]:
            continue
        before = benchmark.make_request(original, row["order"])
        after = benchmark.make_request(revised, row["order"])
        if benchmark.sha(benchmark.serialize(before)) != row["sha256"]:
            raise ValueError("Original request does not match its frozen hash")
        # Check the complete wire request, including both questions and their choices.
        expected_questions = [
            {**item, "instructions": item["instructions"].replace(original["question"], question)}
            for item in before["questions"]
        ]
        if after != {**before, "questions": expected_questions}:
            raise ValueError("A request field other than the wording changed")
        requests.append({
            **row,
            "previous_sha256": row["sha256"],
            "sha256": benchmark.sha(benchmark.serialize(after)),
        })
    if [row["order"] for row in requests] != ["forward", "reverse"]:
        raise ValueError("Expected the two frozen choice orders for one question")

    plan = {
        "template": "argument-source/position-example-v2",
        "registry_version": manifest["registry_version"],
        "registry_sha256": manifest["registry_sha256"],
        "model": manifest["model"],
        "budget": {"items": 1, "requests": 2, "concurrency": 1},
        "parent_input_sha256": benchmark.sha(original_bytes),
        **{key: original_plan[key] for key in ("scope_sha256", "staging_sha256", "capability_gate")},
        "candidate_keys_in_scope": original["static_candidate_keys"],
        "tasks": [revised],
        "requests": requests,
    }
    path = HERE / "shadow-input.json"
    if path.exists():
        if json.loads(path.read_bytes()) != plan:
            raise ValueError("Reconstructed plan differs from the frozen version")
    else:
        benchmark.write_json(path, plan)


if __name__ == "__main__":
    prepare()
