"""Check the paired design and reproduce grouping of the regression results."""
from collections import Counter
import json
import sys

import replay
from replay import BASELINE, packets, packet_requests, read, score


def check_inputs():
    total = 0
    for old, new in zip(packets(), packet_requests(), strict=True):
        k, task, old_body = old
        other_key, other_task, new_body = new
        old_payload, new_payload = json.loads(old_body), json.loads(new_body)
        assert old_payload.pop("instructions") != new_payload.pop("instructions")
        assert k == other_key
        if replay.HERE.name == "v2":
            model_input = json.loads(new_payload["input"])
            notes = model_input.pop("modifier_context", [])
            assert notes == other_task.get("modifier_context", [])
            assert model_input == task
            new_payload["input"] = old_payload["input"]
            if k == "ad30c2fd8521dc2b3cbc":
                statements = notes[0]["top_level_before_placeholder"]
                assert statements[0]["then_lines"] == [874] and statements[1]["lines"] == [875]
        else:
            assert task == other_task
        assert old_payload == new_payload
        total += 1
    assert total == 126


def describe(rows, field):
    return dict(Counter(row[field] for row in rows))


if __name__ == "__main__":
    if "--v2" in sys.argv:
        replay.HERE = replay.HERE / "v2"
        replay.RECEIPTS = replay.HERE / "receipts"
    check_inputs()
    score()
    rows = read(replay.HERE / "scores.json")
    old_matches = read(BASELINE / "strict-matches.json")
    reviewed = read(replay.HERE / "target-review.json")
    assert set(reviewed) == {k for k,r in rows.items() if r["gt"] and r["entry_verdict"]=="confirmed"}
    for label, fn in [("GT",lambda r:r["gt"]), ("control",lambda r:r["control"]),
                      ("other",lambda r:not (r["gt"] or r["control"]))]:
        subset=[r for r in rows.values() if fn(r)]
        print(label, describe(subset,"before"), "->",describe(subset,"entry_verdict"))
    for scored in (old_matches,reviewed):
        hits={rows[k]["gt"] for k,v in scored.items() if v["strict"]}
        print("strict", sum(v["strict"] for v in scored.values()), "entries;", sorted(map(int,hits)), "mechanisms")
