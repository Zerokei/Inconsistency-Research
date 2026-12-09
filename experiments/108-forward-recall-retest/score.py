"""Read-only reconstruction and scoring of the 30 archived model calls."""
import argparse
from collections import Counter
import gzip
import hashlib
from itertools import chain
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "86-full-detector-e2e"


def read(path):
    return json.loads(path.read_bytes())


def frozen_reference(asset):
    root = HERE.parents[1]
    path = root / asset["path"]
    workbench = root / "misc/dataset-workbench"
    backups = workbench.glob(f"*/*/before/{asset['path']}")
    for candidate in chain((path,), backups):
        if not candidate.is_file():
            continue
        data = candidate.read_bytes()
        if hashlib.sha256(data).hexdigest() == asset["sha256"]:
            return json.loads(data)
    raise ValueError(f"Missing frozen reference {asset['sha256']} for {asset['path']}")


def receipt(folder, key, task, cfg):
    rec = read(folder / "receipts" / (key+".json"))
    props = {"verdict":{"type":"string","enum":["confirmed","refuted","unresolved"]}}
    for field in ("address_role","effect","authorization","legal_explanation","missing"):
        props[field] = {"type":"string"}
    props["source_lines"] = {"type":"array","items":{"type":"integer"}}
    schema = {"type":"object","properties":props,"required":list(props),"additionalProperties":False}
    req = {"model":cfg["model"],"reasoning":{"effort":cfg["effort"]},"tools":[],"store":False,
           "max_output_tokens":cfg["max_output_tokens"],"instructions":(folder/"prompt.txt").read_text(),
           "input":json.dumps(task, ensure_ascii=False),"text":{"format":{
               "type":"json_schema","name":"taint_review","strict":True,"schema":schema}}}
    digest = hashlib.sha256(json.dumps(req, ensure_ascii=False).encode()).hexdigest()
    assert rec["request_sha256"] == digest, key
    if rec["status"] != "completed":
        assert rec["status"] not in ("started","not_started")
        return rec["status"], rec
    res = rec["response"]
    assert res["model"] == cfg["model"] and res["max_output_tokens"] == cfg["max_output_tokens"]
    answers = [json.loads(c["text"]) for m in res["output"] if m["type"] == "message"
               for c in m["content"] if c["type"] == "output_text"]
    answer, = answers
    assert answer["verdict"] in props["verdict"]["enum"]
    return answer["verdict"], rec


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="save initial results; never overwrite a changed result")
    args = parser.parse_args()
    cfg = read(HERE/"manifest.json")
    old_cfg = read(BASE/"manifest.json")
    old_tasks = read(BASE/"inputs.json")
    tasks = read(HERE/"inputs.json")
    rows = read(HERE/"assembly.json")
    assert tasks.keys() == rows.keys() == {p.stem for p in (HERE/"receipts").glob("*.json") if ".before-turn" not in p.stem}
    scoring = cfg["evaluation_only"]
    target_by_entry = {key:int(num) for num,keys in scoring["reference_entries"].items() for key in keys}
    reviews = read(HERE/"target-review.json")
    assert set(reviews) == set(target_by_entry)
    registry = json.loads(gzip.decompress((HERE / cfg["registry_snapshot"]).read_bytes()))
    cases = {case["case_id"]: case for case in registry["cases"]}
    for review in reviews.values():
        case = cases[review["case_id"]]
        ref, = [asset for asset in case["assets"] if asset["path"].endswith("/evaluation-reference.json")]
        finding_ids = {finding["id"] for finding in frozen_reference(ref)["findings"]}
        assert review["target_finding"] in finding_ids
        if "other_finding" in review:
            assert review["other_finding"] in finding_ids - {review["target_finding"]}
    direct = set(scoring["direct_mechanisms"])
    hits, counts, totals, changed = set(), Counter(), Counter(), 0
    old_hits, old_confirmed_targets, confirmed_targets = set(), set(), set()
    conditional_hit = False
    matrix = ["# 受托执行的 30 个冻结入口", "",
              "| 项目 | 入口 | 机制 | 实验 86 | 本轮 | 严格匹配或说明 |","|---|---|---|---|---|---|"]
    for key,row in sorted(rows.items(), key=lambda item:(item[1]["project"],item[1]["entry_line"],item[0])):
        new,rec = receipt(HERE,key,tasks[key],cfg)
        old,_ = receipt(BASE,key,old_tasks[key],old_cfg)
        counts[new] += 1
        changed += int(new != old)
        for col in ("input_tokens","output_tokens"):
            totals[col] += rec.get("response",{}).get("usage",{}).get(col,0)
        num = target_by_entry.get(key)
        note = "冻结目标外报警，留待精确率复核" if new == "confirmed" else "—"
        if num is not None:
            review = reviews[key]
            assert review["verdict"] == new
            note = review["reason"]
            if num in direct:
                if old == "confirmed":
                    old_confirmed_targets.add(num)
                if new == "confirmed":
                    confirmed_targets.add(num)
                if review["baseline_root_match"]:
                    assert old == "confirmed"
                    old_hits.add(num)
            if review["root_match"]:
                assert new == "confirmed"
                if num in direct:
                    hits.add(num)
                else:
                    assert num == scoring["conditional_mechanism"]
                    conditional_hit = True
        matrix.append(f'| {row["project"]} | `{row["name"]}` L{row["entry_line"]} | {num or "—"} | {old} | [{new}](receipts/{key}.json) | {note} |')
    summary = {"tasks":len(tasks), "projects":len({r["project"] for r in rows.values()}),
               "evidence_modes":dict(Counter(r["mode"] for r in rows.values())),
               "outcomes":dict(counts),"changed_verdicts_vs_86":changed,"hits":sorted(hits),"misses":sorted(direct-hits),
               "direct_recall":[len(hits),len(direct)],"conditional_hit":conditional_hit,
               "baseline_roots_rescored":sorted(old_hits),
               "baseline_direct_recall_rescored":[len(old_hits),len(direct)],
               "baseline_target_entries_confirmed":sorted(old_confirmed_targets),
               "target_entries_confirmed":sorted(confirmed_targets),
               "direct_target_matching_alarms":[sum(r["root_match"] for k,r in reviews.items() if target_by_entry[k] in direct),
                                                 counts["confirmed"]],"usage":dict(totals)}
    for name,body in (("summary.json",json.dumps(summary,ensure_ascii=False,indent=2)+"\n"),("matrix.md","\n".join(matrix)+"\n")):
        path = HERE / name
        if args.write and not path.exists():
            with path.open("x") as out:
                out.write(body)
        assert path.read_text() == body
    print(json.dumps(summary,ensure_ascii=False))


if __name__ == "__main__":
    main()
