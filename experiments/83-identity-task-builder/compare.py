"""Compare exactly the archived entry-level tasks. Network is never used."""
import argparse
import importlib.util
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / "82-external-identity-taint"
sys.path.insert(0, str(PREV))
from prepare import read
import score as baseline


def rows():
    # Use the original scoring keys and the exact same response decoder.
    spec = importlib.util.spec_from_file_location("score_new_packets", PREV / "score.py")
    new = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(new)
    new.HERE = HERE
    old_rows, old_usage = baseline.summarize()
    new_rows, new_usage = new.summarize()
    assert [r["id"] for r in old_rows] == [r["id"] for r in new_rows]
    return list(zip(old_rows, new_rows)), old_usage, new_usage


def check_inputs():
    old = read(PREV / "inputs.json")
    tasks = read(HERE / "inputs.json")
    assert old.keys() == tasks.keys()
    assert (PREV / "prompt.txt").read_bytes() == (HERE / "prompt.txt").read_bytes()
    counts = Counter()
    for k, task in tasks.items():
        assert old[k]["source_lines"] == task["source_lines"] and old[k]["entry"] == task["entry"]
        visible = {int(s.split()[0]) for s in task["source_lines"]}
        represented = set()
        for u in task["scoped_observations"]:
            assert u["address_sources"] and u["calls"]
            for anchor in [*u["calls"], u["effect"]]:
                assert anchor["line"] in visible
                assert all(arm["line"] in visible for arm in anchor["lexical_arms"])
            for call in u["calls"]:
                counts["address_calls"] += 1
                counts["unique_receiver"] += len(call["receivers"]) == 1
                counts["calls_with_lexical_arm"] += bool(call["lexical_arms"])
            route = u["path"] if "path" in u else [u["calls"][0]["line"],u["effect"]["line"]]
            represented.add(tuple(route))
            counts["units"] += 1
        assert represented == set(map(tuple, old[k]["observations"]))
    return counts


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--matrix", action="store_true")
    args.add_argument("--review", action="store_true")
    opts = args.parse_args()
    check = check_inputs()
    paired, usage_a, usage_b = rows()
    if opts.matrix:
        print("# 同入口配对裁决\n")
        print("|项目|入口|评估身份|82|83|83 回执|\n|---|---|---|---|---|---|")
    else:
        print("structural checks",dict(check),"baseline tokens",usage_a,"new tokens",usage_b)
    for group in [True,False]:
        subset = [(a,b) for a,b in paired if bool(b["mechanisms"])==group]
        if not opts.matrix:
            print("GT entries" if group else "control entries",dict(Counter((a["verdict"],b["verdict"]) for a,b in subset)))
        for a,b in subset:
            if opts.matrix:
                title = ",".join(b["mechanisms"]) or b["control_reason"]
                print(f'|{b["project"]}|{b["entry"]} L{b["line"]}|{title}|{a["verdict"]}|{b["verdict"]}|[原文](receipts/{b["id"]}.json)|')
            elif opts.review and (group or b["verdict"]=="confirmed"):
                print(b["id"][:8],b["entry"],a["verdict"],b["verdict"],b["outside_lines"],
                      (b["answer"] or {}).get("effect",""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
