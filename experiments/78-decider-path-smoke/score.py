"""Read-only scoring of the frozen requests and raw OpenRouter responses."""
import hashlib
import json
import math
from pathlib import Path

here = Path(__file__).resolve().parent
manifest = json.loads((here / "manifest.json").read_bytes())
packets = json.loads((here / "requests.json").read_bytes())
choices = {"concern", "explained", "insufficient"}
assert len(packets) == len(manifest["items"]) == 10
scores = {policy: {"sent": 0, "gt_kept": 0, "noise_removed": 0} for policy in ["strict", "conservative"]}
totals = {"input_tokens": 0, "output_tokens": 0, "cost": 0}
question_sets = set()
for item in manifest["items"]:
    packet = packets[item["item"]]
    packet_bytes = (json.dumps(packet, ensure_ascii=False, indent=2) + "\n").encode()
    question_sets.add(json.dumps(packet["questions"], sort_keys=True))
    receipt = json.loads((here / "responses" / (item["item"] + ".json")).read_bytes())
    assert hashlib.sha256(packet_bytes).hexdigest() == item["request_sha256"] == receipt["request_sha256"]
    result = receipt["response"]
    assert result["model"] == "perplexity/pplx-decider-v1.3-20261112"
    answer = result["answers"]["route"]
    probs = answer["probabilities"]
    assert set(probs) == choices and math.isclose(sum(probs.values()), 1.0, abs_tol=0.001)
    assert answer["choice"] == max(probs, key=probs.get)
    for policy, values in scores.items():
        send = answer["choice"] == "concern" or (policy == "conservative" and answer["choice"] == "insufficient")
        values["sent"] += send
        values["gt_kept"] += send and item["oracle"] == "gt"
        values["noise_removed"] += not send and item["oracle"] == "noise"
    for key in totals:
        totals[key] += result["usage"][key]
assert len(question_sets) == 1
print(json.dumps({"policies":scores,"usage":totals}, indent=2))
