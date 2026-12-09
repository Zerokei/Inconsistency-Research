"""Read-only check of the paired request hashes and provider-reported usage."""
import json
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent / "86-full-detector-e2e"


def load(path):
    return json.loads(path.read_bytes())


def verify():
    settings = load(HERE / "manifest.json")
    previous = load(PARENT / "manifest.json")
    original_tasks = load(PARENT / "inputs.json")
    tasks = load(HERE / "inputs.json")
    assert sha256((PARENT / "manifest.json").read_bytes()).hexdigest() == settings["parent_manifest_sha256"]
    assert tasks.keys() == set(settings["selection"].values())
    assert previous["max_output_tokens"] == 4000 and settings["max_output_tokens"] == 16000
    properties = {"verdict": {"type": "string", "enum": ["confirmed", "refuted", "unresolved"]}}
    for field in ("address_role", "effect", "authorization", "legal_explanation", "missing"):
        properties[field] = {"type": "string"}
    properties["source_lines"] = {"type": "array", "items": {"type": "integer"}}
    original_schema = {"type": "object", "properties": properties,
                       "required": list(properties), "additionalProperties": False}
    for case, key in settings["selection"].items():
        assert original_tasks[key] == tasks[key]
        for folder, config in [(PARENT, previous), (HERE, settings)]:
            for file, field in [("inputs.json", "tasks_sha256"), ("prompt.txt", "prompt_sha256")]:
                assert sha256((folder / file).read_bytes()).hexdigest() == config[field]
            r = load(folder / "receipts" / (key + ".json"))
            response = r["response"]
            fmt = response["text"]["format"]
            request = {
                "model": config["model"], "reasoning": {"effort": config["effort"]}, "tools": [], "store": False,
                "max_output_tokens": config["max_output_tokens"], "instructions": (folder / "prompt.txt").read_text(),
                "input": json.dumps(tasks[key], ensure_ascii=False),
                "text": {"format": {"type": fmt["type"], "name": fmt["name"], "strict": fmt["strict"], "schema": fmt["schema"]}},
            }
            assert fmt["schema"] == original_schema
            request["text"]["format"]["schema"] = original_schema
            raw = json.dumps(request, ensure_ascii=False).encode()
            assert sha256(raw).hexdigest() == r["request_sha256"]
            if folder == PARENT:
                baseline = request.copy()
            else:
                assert {**request, "max_output_tokens": 4000} == baseline
            assert response["max_output_tokens"] == config["max_output_tokens"]
            assert response["model"] == config["model"] and response["reasoning"]["effort"] == config["effort"]
            u = response["usage"]
            reasoning = u["output_tokens_details"]["reasoning_tokens"]
            verdict = r["status"]
            if verdict == "completed":
                contents = [c["text"] for o in response["output"] for c in o.get("content", []) if c["type"] == "output_text"]
                verdict = json.loads("".join(contents))["verdict"]
            print(case, config["max_output_tokens"], u["input_tokens"], reasoning,
                  u["output_tokens"] - reasoning, u["output_tokens"], verdict)


if __name__ == "__main__":
    verify()
