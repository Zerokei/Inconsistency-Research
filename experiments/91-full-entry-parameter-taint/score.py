"""Score preserved receipts against frozen mechanism identities; never call a model."""
import argparse
from collections import Counter
import json

from census import HERE, BASE, PREV, RECEIPTS, PILOT, packets, read, digest, summarize, verified_json


def outcome(rec):
    response = rec.get("response", {})
    parts = [p["text"] for msg in response.get("output", []) for p in msg.get("content", [])
             if p.get("type") == "output_text"]
    return json.loads(parts[0]) if response.get("status") == "completed" and len(parts) == 1 else {}


def collect():
    m = read(HERE / "manifest.json")
    inv = read(BASE / "inventory.json")
    old_notes = read(BASE / "adjudications.json")
    reference = verified_json(BASE / "reference.json", m["reference_sha256"])["identity"]
    targets = {k: g for g, ks in reference.items() for k in ks}
    controls = {}
    for old_id, row in verified_json(HERE.parent / "82-external-identity-taint/evaluation.json",
                                     m["control_sha256"]).items():
        k = digest(json.dumps(["identity", row["project"], old_id], ensure_ascii=False).encode())[:20]
        if row["control_reason"]:
            controls[k] = row["control_reason"]
    assert len(controls) == 57 and controls.keys() <= m["requests"].keys() and not controls.keys() & targets.keys()
    rows = {}
    for k, task, body in packets():
        assert digest(body) == m["requests"][k]
        p = RECEIPTS / (k + ".json")
        old = read(BASE / "receipts" / p.name)
        rec = read(p) if p.exists() else {}
        if rec:
            assert rec["request_sha256"] == digest(body)
        if k == PILOT:
            assert p.read_bytes() == (PREV / "receipts" / p.name).read_bytes()
        before = outcome(old).get("verdict", old["status"])
        scored = summarize(task, outcome(rec).get("decisions", []))
        rows[k] = dict(project=inv[k]["project"], entry=inv[k]["name"], gt=targets.get(k),
                       control=controls.get(k), previous=before, previous_strict=old_notes.get(k,{}).get("status")=="target",
                       status=rec.get("status","pending"), **scored,
                       usage={prefix: {f: r.get("response",{}).get("usage",{}).get(f,0)
                                       for f in ["input_tokens","output_tokens"]}
                              for prefix,r in [("old",old),("new",rec)]})
    return rows


def compute(rows, matched):
    result = {}
    keys = {k for k,r in rows.items() if r["gt"] and r["entry_verdict"] == "confirmed"}
    assert matched.keys()==keys, "Strict matching requires reviewing each positive target entry"
    for arm in ["old", "new"]:
        v = "previous" if arm=="old" else "entry_verdict"
        strict = {k for k,r in rows.items() if (r["previous_strict"] if arm=="old" else matched.get(k,{}).get("strict"))}
        alerts = {k for k,r in rows.items() if r[v]=="confirmed"}
        assert strict <= alerts
        result[arm] = dict(verdicts=dict(Counter(r[v] for r in rows.values())), strict_entries=len(strict),
                           hits=sorted({int(rows[k]["gt"]) for k in strict}), alerts=len(alerts),
                           controls=dict(Counter(r[v] for r in rows.values() if r["control"])),
                           usage={f: sum(r["usage"][arm][f] for r in rows.values()) for f in ("input_tokens","output_tokens")})
    result["transitions"] = dict(Counter(f"{r['previous']} -> {r['entry_verdict']}" for r in rows.values()))
    result["service_status"] = dict(Counter(r["status"] for r in rows.values()))
    result["parameter_verdicts"] = dict(Counter(p["verdict"] for r in rows.values() for p in r["parameters"].values()))
    result["incomplete_addresses"] = sum(len(r["incomplete_ids"]) for r in rows.values())
    result["new_usage_excluding_pilot"] = {f: sum(r["usage"]["new"][f] for k,r in rows.items() if k!=PILOT)
                                         for f in ("input_tokens","output_tokens")}
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--targets",action="store_true")
    parser.add_argument("--write",action="store_true")
    args = parser.parse_args()
    rows = collect()
    if args.targets:
        for k,r in rows.items():
            if r["gt"]:
                print(r["gt"],k,r["status"],r["entry_verdict"],[p["reason"] for p in r["parameters"].values()])
        return
    assert not any(r["status"] in ("pending","started") for r in rows.values())
    reviewed=read(HERE/"strict-matches.json")
    summary=compute(rows,reviewed)
    text=["# 入口配对矩阵","","| 项目 | 入口 | 评估身份 | 旧版 | 新版 | 完整作答 |",
          "|---|---|---|---|---|---|"]
    for k,r in sorted(rows.items(),key=lambda x:(x[1]["project"],x[1]["entry"],x[0])):
        label=r["gt"] or ("冻结对照" if r["control"] else "未登记为目标")
        text.append(f'| {r["project"]} | {r["entry"]} | {label} | {r["previous"]} | [{r["entry_verdict"]}](receipts/{k}.json) | {"是" if r["complete"] else "否"} |')
    def save(name, content):
        p = HERE/name
        if args.write:
            p.write_text(content)
        else:
            assert p.read_text()==content, name
    save("matrix.md","\n".join(text)+"\n")
    for name,value in [("scores.json", rows),("summary.json", summary)]:
        save(name,json.dumps(value,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
