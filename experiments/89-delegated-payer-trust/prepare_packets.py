"""Prepare the paired replay without loading evaluation labels."""
import json
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent / "86-full-detector-e2e"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def freeze(path, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    if path.exists():
        assert path.read_bytes() == data, path
    else:
        path.write_bytes(data)


if __name__ == "__main__":
    settings = json.loads((PARENT / "manifest.json").read_bytes())
    assert digest(PARENT / "inputs.json") == settings["tasks_sha256"]
    assert digest(PARENT / "prompt.txt") == settings["prompt_sha256"]
    assert (HERE / "prompt.txt").read_bytes().startswith((PARENT / "prompt.txt").read_bytes())
    rows = json.loads((PARENT / "inventory.json").read_bytes())
    inputs = json.loads((PARENT / "inputs.json").read_bytes())
    tasks = {k: t for k, t in inputs.items() if rows[k]["family"] == "order"}
    assert len(tasks) == 26
    freeze(HERE / "inputs.json", tasks)
    freeze(HERE / "manifest.json", {
        "experiment": 89, "parent_manifest_sha256": digest(PARENT / "manifest.json"),
        "question": "可信执行者按职责履职时，业务代扣报警和严格根因召回怎样变化？",
        "selection": "实验86全部26个order入口，输入逐项相同，无工具，无语义重试。",
        "evaluation": "同实验86的入口级严格Precision和机制级Recall，其他家族沿用原回执，逐项复核新报警。",
        "registry_sha256": settings["registry_sha256"], "source_hashes": sorted({rows[k]["source"] for k in tasks}),
        "model": settings["model"], "effort": settings["effort"], "max_output_tokens": settings["max_output_tokens"],
        "max_turns": len(tasks), "tasks_sha256": digest(HERE / "inputs.json"), "prompt_sha256": digest(HERE / "prompt.txt"),
    })
