"""Verify full-cohort selection, paired outcomes and strict target accounting."""
from collections import Counter

from current import BASELINE, HERE, main, read


def verify():
    main("verify")
    old = read(BASELINE / "scores.json")
    new = read(HERE / "scores.json")
    routing = read(HERE / "scope.json")
    m = read(HERE / "manifest.json")
    strict = read(BASELINE / "strict-matches.json")
    assert new.keys() == old.keys() == routing.keys() == m["requests"].keys()
    for key, row in new.items():
        if not routing[key]:
            assert row["origin"] == "../../91-full-entry-parameter-taint"
            assert row["parameters"] == old[key]["parameters"]
        else:
            assert row["origin"] != "../../91-full-entry-parameter-taint"
        if row["gt"]:
            assert not routing[key], "Changed target request needs a fresh semantic review"
    assert all(new[k]["entry_verdict"] == "confirmed" for k in strict)
    for subset in [list(new.values()), [r for r in new.values() if r["control"]]]:
        print(dict(Counter(r["before"] for r in subset)), "->",
              dict(Counter(r["entry_verdict"] for r in subset)))
    print("strict entries:",len(strict),"strict mechanisms:",len({new[k]["gt"] for k in strict}))
    print("changes:",[(r["project"],r["entry"],r["before"],r["entry_verdict"])
                      for r in new.values() if r["before"] != r["entry_verdict"]])


if __name__ == "__main__":
    verify()
