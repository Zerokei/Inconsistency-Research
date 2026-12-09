"""Read both sets of receipts and replace only the order-family results in the projection."""
import argparse
import json
from collections import Counter
from hashlib import sha256

from prepare_packets import HERE, PARENT, digest, freeze


def load(path):
    return json.loads(path.read_bytes())


def read_outcome(folder, key, packet, config):
    receipt = load(folder / "receipts" / (key + ".json"))
    response = receipt["response"]
    assert receipt["status"] == response["status"] in {"completed", "incomplete"}
    assert response["max_output_tokens"] == config["max_output_tokens"]
    assert response["model"] == config["model"] and response["reasoning"]["effort"] == config["effort"]
    props = {"verdict": {"type": "string", "enum": ["confirmed", "refuted", "unresolved"]}}
    props.update({k: {"type": "string"} for k in ("address_role", "effect", "authorization", "legal_explanation", "missing")})
    props["source_lines"] = {"type": "array", "items": {"type": "integer"}}
    schema = {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    request = dict(model=config["model"], reasoning={"effort": config["effort"]}, tools=[], store=False,
                   max_output_tokens=config["max_output_tokens"], instructions=(folder / "prompt.txt").read_text(),
                   input=json.dumps(packet, ensure_ascii=False),
                   text={"format": dict(type="json_schema", name="taint_review", strict=True, schema=schema)})
    assert receipt["request_sha256"] == sha256(json.dumps(request, ensure_ascii=False).encode()).hexdigest()
    if response["status"] == "incomplete":
        return "incomplete", response["usage"]
    result = json.loads(next(c["text"] for o in response["output"] for c in o.get("content", []) if c["type"] == "output_text"))
    return result["verdict"], response["usage"]


def score():
    configs = {p: load(p / "manifest.json") for p in (PARENT, HERE)}
    for folder, cfg in configs.items():
        assert digest(folder / "prompt.txt") == cfg["prompt_sha256"]
        assert digest(folder / "inputs.json") == cfg["tasks_sha256"]
    assert digest(PARENT / "manifest.json") == configs[HERE]["parent_manifest_sha256"]
    for k in ("max_output_tokens", "model", "effort"):
        assert configs[HERE][k] == configs[PARENT][k]
    baseline = load(PARENT / "summary.json")
    originals = load(PARENT / "inputs.json")
    packets = load(HERE / "inputs.json")
    inventory = load(PARENT / "inventory.json")
    assert packets == {k: originals[k] for k, r in inventory.items() if r["family"] == "order"}
    assert set(packets) == {p.stem for p in (HERE / "receipts").glob("*.json")}
    for h in configs[HERE]["source_hashes"]:
        assert digest(PARENT.parents[1] / configs[PARENT]["source_hashes"][h]) == h
    notes = load(HERE / "adjudications.json")
    refs = load(PARENT / "reference.json")["order"]
    targets = {k: int(g) for g, keys in refs.items() for k in keys}
    paired, decisions, reviews, usage, hits = {}, Counter(), Counter(), Counter(), set()
    old_counts = Counter()
    for key, packet in packets.items():
        old, _ = read_outcome(PARENT, key, packet, configs[PARENT])
        new, tokens = read_outcome(HERE, key, packet, configs[HERE])
        old_counts[old] += 1
        decisions[new] += 1
        for field in ("input_tokens", "output_tokens"):
            usage[field] += tokens[field]
        review = notes[key]["status"] if new == "confirmed" else None
        if review:
            assert review in {"target", "different", "pending"}
            reviews[review] += 1
        if review == "target":
            hits.add(targets[key])
        paired[key] = dict(project=inventory[key]["project"], entry=inventory[key]["name"], line=inventory[key]["line"],
                           gt=targets.get(key), old=old, new=new, review=review)
    assert set(notes) == {k for k, row in paired.items() if row["new"] == "confirmed"}
    before = baseline["families"]["order"]
    assert old_counts == Counter(before["decisions"])
    other_hits = set().union(*(s["hits"] for f, s in baseline["families"].items() if f != "order"))
    def overlay(key, counts):
        values = Counter(baseline["all"][key])
        values.subtract(before[key])
        values.update(counts)
        return dict(values)
    return dict(family=dict(decisions=dict(decisions), reviews=dict(reviews), hits=sorted(hits)),
                full_projection=dict(decisions=overlay("decisions", decisions), reviews=overlay("reviews", reviews),
                                     hits=sorted(other_hits | hits)), usage=dict(usage), paired=paired)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    result = score()
    if args.freeze:
        freeze(HERE / "summary.json", result)
    else:
        assert load(HERE / "summary.json") == result
    print(json.dumps({k: v for k, v in result.items() if k != "paired"}, ensure_ascii=False))
