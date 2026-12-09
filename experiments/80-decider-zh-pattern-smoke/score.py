"""Verify and compare the paired Chinese prompt decisions without contacting the API."""
import json
import math
from collections import Counter

from prepare import CENSUS, HERE, PROMPT, digest, encoded, read


def check_answer(response, version, choices):
    assert response["model"] == version
    answer = response["answers"]["route"]
    probabilities = answer["probabilities"]
    assert answer["type"] == "choice" and set(probabilities) == choices
    assert all(0 <= p <= 1 for p in probabilities.values())
    assert math.isclose(sum(probabilities.values()), 1.0, abs_tol=0.001)
    assert answer["choice"] == max(probabilities, key=probabilities.get)
    return answer


def score():
    manifest = read(HERE / "manifest.json")
    raw = (HERE / "requests.json").read_bytes()
    assert digest(raw) == manifest["requests_sha256"]
    assert digest(PROMPT.read_bytes()) == manifest["prompt_sha256"]
    packets, previous = json.loads(raw), read(CENSUS / "requests.json")
    version = manifest["response_version"]
    questions = read(PROMPT)
    assert len(packets) == len(manifest["items"]) == manifest["budget"]["requests"] == 10
    table = []
    totals = Counter()
    for item in manifest["items"]:
        packet = packets[item["item"]]
        old_key = item["baseline_request"]
        assert digest(encoded(previous[old_key])) == old_key
        assert packet == {**previous[old_key], "questions": questions}
        assert digest(encoded(packet["state"])) == item["state_sha256"]
        receipt = read(HERE / "responses" / (item["item"] + ".json"))
        assert digest(encoded(packet)) == item["request_sha256"] == receipt["request_sha256"]
        old_raw = (CENSUS / "responses" / (old_key + ".json")).read_bytes()
        assert digest(old_raw) == item["baseline_receipt_sha256"]
        baseline = json.loads(old_raw)
        assert baseline["request_sha256"] == old_key
        old = check_answer(baseline["response"], version, {"concern", "explained", "insufficient"})
        current = check_answer(receipt["response"], version, set(questions["route"]["criteria"]))
        choice = current["choice"]
        for key in ("input_tokens", "output_tokens", "cost"):
            totals[key] += receipt["response"]["usage"][key]
        table.append({
            "project": item["project"], "entry": item["entry"], "oracle": item["oracle"],
            "expected_pattern": item["expected_pattern"], "baseline_choice": old["choice"],
            "choice": choice, "winning_probability": current["probabilities"][choice],
            "old_forward": old["choice"] != "explained", "new_forward": choice in {"concern", "insufficient"},
        })
    policies = {}
    for key in ("old_forward", "new_forward"):
        policies[key] = {
            "sent": sum(row[key] for row in table),
            "gt_kept": sum(row[key] and row["oracle"] == "gt" for row in table),
            "noise_removed": sum(not row[key] and row["oracle"] == "noise" for row in table),
        }
    return {"policies": policies, "exact_pattern_agreement": sum(
        row["expected_pattern"] == row["choice"] for row in table
    ), "usage": dict(totals), "rows": table}


if __name__ == "__main__":
    print(json.dumps(score(), ensure_ascii=False, indent=2))
