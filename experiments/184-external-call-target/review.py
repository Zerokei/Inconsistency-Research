"""Validate the post-selection review against source locations and the frozen entry sets."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "183-business-config-corpus"


def load(directory, name):
    return json.loads((directory / name).read_bytes())


def check():
    entries = {r["key"]: r for r in load(HERE, "inventory.json")}
    delta = load(HERE, "delta.json")
    previously = {r["key"]: r for r in load(OLD, "inventory.json")}
    baseline = {r["id"]: r for r in load(OLD, "baseline.json")}
    review = load(HERE, "gt-review.json")
    units = {u["sha"]:u for u in load(OLD, "units.json")}
    for item in review:
        e = entries[item["key"]]
        assert item["key"] in delta["added"] and item["key"] not in previously
        assert any(v["field"] == item["field"] and v["write"] == item["write"]
                   and item["use"] in [u["line"] for u in v["uses"]] for v in e["evidence"])
        assert any(i["case"] in path.split("/") for i in baseline[item["root"]]["items"]
                   for path in units[e["source"]]["aliases"])
    recovered = [r["root"] for r in review if r["scope"] == "business"]
    assert len(recovered) == len(set(recovered))
    print("新增业务关系", ", ".join(recovered))


if __name__ == "__main__":
    check()
