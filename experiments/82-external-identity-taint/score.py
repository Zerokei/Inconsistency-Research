"""Summarize archived response states without treating unsupported positives as GT."""
import argparse
import json
from collections import Counter

from prepare import HERE, read, sha


def summarize():
    m = read(HERE / "manifest.json")
    for name, attr in [("inputs.json", "tasks_sha256"), ("evaluation.json", "evaluation_sha256")]:
        assert sha((HERE / name).read_bytes()) == m[attr]
    keys = read(HERE / "evaluation.json")
    inputs = read(HERE / "inputs.json")
    assert keys.keys() == inputs.keys()
    table = []
    usage = Counter()
    for k, key in keys.items():
        receipt = HERE / "receipts" / (k + ".json")
        state = read(receipt) if receipt.exists() else {"status": "pending"}
        data = state.get("response", {})
        for metric in ["input_tokens", "output_tokens"]:
            usage[metric] += (data.get("usage") or {}).get(metric, 0)
        row = dict(id=k, **key, verdict=state["status"], outside_lines=[], answer=None)
        if data.get("status") == "completed":
            texts = [p["text"] for msg in data["output"] if msg["type"] == "message"
                     for p in msg["content"] if p["type"] == "output_text"]
            assert len(texts) == 1 and data["model"] == m["model"]
            ans = json.loads(texts[0])
            assert ans["verdict"] in {"confirmed", "refuted", "unresolved"}
            valid = {int(line.split()[0]) for line in inputs[k]["source_lines"]}
            row.update(verdict=ans["verdict"], answer=ans,
                       outside_lines=sorted(set(ans["source_lines"])-valid))
        table.append(row)
    return table, usage


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", action="store_true")
    parser.add_argument("--matrix", action="store_true", help="print all rows as Markdown")
    args = parser.parse_args()
    table, usage = summarize()
    if args.matrix:
        print("# 入口复核矩阵")
        print("\n| 项目 | 入口 | 评估身份 | 模型裁决 | 回执 |")
        print("|---|---|---|---|---|")
        for row in table:
            label = ", ".join(row["mechanisms"]) or row["control_reason"]
            link = f'[查看](receipts/{row["id"]}.json)'
            print(f'| {row["project"]} | {row["entry"]} L{row["line"]} | {label} | {row["verdict"]} | {link} |')
        return
    for group in ("GT", "control"):
        rows = [r for r in table if bool(r["mechanisms"]) == (group == "GT")]
        print(group, dict(Counter(r["verdict"] for r in rows)))
    print("usage", dict(usage))
    if args.rows:
        for r in table:
            if r["mechanisms"] or r["verdict"] == "confirmed":
                print(r["id"][:8], r["mechanisms"] or r["control_reason"], r["entry"],
                      r["verdict"], r["outside_lines"], (r["answer"] or {}).get("effect", ""))


if __name__ == "__main__":
    main()
