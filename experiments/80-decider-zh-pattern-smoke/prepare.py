"""Freeze the ten previous smoke observations with the Chinese pattern-choice prompt."""
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SMOKE = HERE.parent / "78-decider-path-smoke"
CENSUS = HERE.parent / "79-decider-path-census"
PROMPT = CENSUS / "prompt-v2/questions.json"
NOISE_PATTERN = {
    "7b1504d459d6b5fa": "qualified",
    "49b5987796ca66cb": "object_scoped",
    "b9b72d84205a8ac0": "qualified",
    "dbc346102b72fffc": "qualified",
    "70cc4aeb91f887a8": "effect_verified",
}


def read(path):
    return json.loads(path.read_bytes())


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def freeze(path, raw):
    if path.exists():
        assert path.read_bytes() == raw, path
    else:
        with path.open("xb") as stream:
            stream.write(raw)


def main():
    smoke = read(SMOKE / "manifest.json")
    first_requests = read(SMOKE / "requests.json")
    census = read(CENSUS / "manifest.json")
    baseline_raw = (CENSUS / "requests.json").read_bytes()
    assert digest(baseline_raw) == census["requests_sha256"]
    baseline = json.loads(baseline_raw)
    questions = read(PROMPT)
    assert set(questions["route"]["criteria"]) == {
        "qualified", "object_scoped", "effect_verified", "concern", "insufficient"
    }
    items, packets = [], {}
    for ref in smoke["items"]:
        original = first_requests[ref["item"]]
        assert digest(encoded(original)) == ref["request_sha256"]
        observation = original["state"]["observation"]
        match, = [row for row in census["items"] if row["id"] == ref["entry_id"]
                  and row["source"] == ref["source_sha256"] and row["lines"] == observation]
        previous = baseline[match["request"]]
        assert digest(encoded(previous)) == match["request"]
        assert set(previous) == {"model", "questions", "state"}
        assert set(previous["state"]) == {"entry", "source_lines", "observation"}
        packet = {**previous, "questions": questions}
        key = digest(encoded(packet))
        packets[key] = packet
        old_file = CENSUS / "responses" / (match["request"] + ".json")
        items.append({
            "item": key, "request_sha256": key,
            "smoke_id": ref["item"], "project": ref["project"], "entry": ref["entry"],
            "entry_id": ref["entry_id"], "source_path": ref["source_path"],
            "source_sha256": match["source"], "entry_line": match["line"],
            "observation": observation, "state_sha256": digest(encoded(previous["state"])),
            "baseline_request": match["request"], "baseline_receipt_sha256": digest(old_file.read_bytes()),
            "oracle": ref["oracle"], "expected_pattern": (
                "concern" if ref["oracle"] == "gt" else NOISE_PATTERN[ref["item"]]
            ),
        })
    assert Counter(i["oracle"] for i in items) == {"gt": 5, "noise": 5}
    assert len(packets) == len(items) == 10
    raw = encoded(packets)
    manifest = {
        "experiment": 80, "registry_version": census["registry_version"],
        "registry_sha256": census["registry_sha256"], "endpoint": census["endpoint"],
        "model": census["model"], "response_version": "perplexity/pplx-decider-v1.3-20261112",
        "question": "Chinese five-pattern routing with unchanged source evidence versus experiment 79",
        "selection": "Exact ten entries and ordered observations selected in 78, with the matching source states from 79.",
        "scoring": "Highest-probability option. qualified, object_scoped, effect_verified prune the observation. concern and insufficient forward it. Missing/invalid answers remain unresolved. Static outside-scope findings are not evaluated.",
        "budget": {"requests": 10, "concurrency": 1, "semantic_retries": 0},
        "prompt": "../79-decider-path-census/prompt-v2/questions.json",
        "prompt_sha256": digest(PROMPT.read_bytes()), "requests_sha256": digest(raw),
        "items": items,
    }
    freeze(HERE / "requests.json", raw)
    freeze(HERE / "manifest.json", encoded(manifest))
    print("Frozen and verified 10 Chinese requests from 9 projects.")


if __name__ == "__main__":
    main()
