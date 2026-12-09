"""Freeze and replay all historical development and project-control entries."""
import argparse
from collections import Counter
import fcntl
import gzip
import json
from runpy import run_path
from apply import HERE, api, apply, requests_for

ROOT = HERE.parents[1]
BASE = HERE.parent / "149-receiver-declaration-evidence"
CONTROLS = HERE.parent / "155-receiver-project-controls"


def jobs():
    proofs = api.read(HERE / "certificates.json")
    by_task = {r["task"]:r for r in proofs}
    previous = run_path(str(BASE / "replay.py"))
    rows = []
    for packet, body, directory in previous["selected_jobs"](True):
        receipt = previous["decide"](packet, body, directory, False)
        rows.append(("development", packet, receipt, by_task[packet["id"]]))
    controls = run_path(str(CONTROLS / "trial155.py"))
    for row in controls["samples"]():
        packet = row["packet"]
        receipt = controls["decide"](packet, controls["make_request"](packet,20_000), CONTROLS, False)
        rows.append(("control", packet, receipt, by_task[packet["id"]]))
    if len(rows) != len({r[1]["id"] for r in rows}) or len(rows) != len(proofs) or len(rows) != len(by_task):
        raise ValueError("Cohort differs")
    if any(receipt["status"] != "completed" for _, _, receipt, _ in rows):
        raise ValueError("Invalid primary answer")
    return rows


def config(rows):
    frozen = api.read(BASE / "manifest.json")
    base_proof = HERE.parent / "128-receiver-exclusion-proofs"
    files = [HERE / n for n in ("partition.cjs","rebuild.cjs","apply.py","prompt.txt","trial.py","certificates.json")]
    files.extend([base_proof / "context.cjs", base_proof / "authority.cjs", BASE / "manifest.json",
                  BASE / "packets.json.gz", BASE / "results.json", CONTROLS / "manifest.json", CONTROLS / "packets.json.gz",
                  HERE.parent / "119-source-authorization-workload/inventory.json",
                  HERE.parent / "152-receiver-claim-review/review_claims.py"])
    requests = {}
    for cohort, p, r, proof in rows:
        prepared = requests_for(p, r["answer"], proof)
        requests[p["id"]] = dict(cohort=cohort, primary=r["request_sha256"],
                                 review=api.sha(prepared[0]) if prepared else None)
    return dict(experiment=159, registry_version=236, registry_sha256=frozen["registry_sha256"],
                registry_snapshot=frozen["registry_snapshot"],source_inventory=frozen["source_inventory"],
                targets=frozen["targets"], selection="全部 149 的 32 项及 155 的 7 项项目外暂缓对照。基线固定，不按标签选择入口。",
                question="同一接收端存储的调用者分区能否为原报警提供可重复的反证？",
                budget="新源码分析 39 项。仅在取得完整证书且初判有确认项时进行两次同正文提交；gpt-6-luna/high/10k。不得按语义重试。",
                policy="逐效果两次均有效且明确反驳才撤回。其余保留基线；不补报新根因。技术失败单列。",
                evaluation="开发集逐根因沿用 149 判词和分母；项目外沿用 155，单列报警数与证书触发数。",
                hashes={str(f.relative_to(ROOT)):api.sha(f.read_bytes()) for f in files}, requests=requests)


def score(rows, live):
    prior = api.read(BASE / "results.json")
    truth = {r["task_id"]:r for r in prior["entries"]}
    roots, withdrawn, decisions = {}, [], {}
    for cohort, p, rec, proof in rows:
        classified, checks = apply(p, rec["answer"], proof, HERE, live)
        task = p["id"]
        flags = [i for i,e in enumerate(classified["effects"]) if e["verdict"] == "confirmed"]
        decisions[task] = dict(cohort=cohort, primary_sha256=rec["request_sha256"], retained_effects=flags,
                               has_certificate=bool(proof["certificate"]), checks=checks)
        if cohort == "control":
            continue
        reference = truth[task]
        if reference["request_sha256"] != rec["request_sha256"]:
            raise ValueError("Changed primary response")
        for i,(actual,e) in enumerate(zip(rec["answer"]["effects"],reference["effects"],strict=True)):
            if (actual["effect"],actual["verdict"]) != (e["effect"],e["verdict"]):
                raise ValueError("Changed effect")
            if actual["verdict"] == "confirmed":
                if i in flags:
                    roots[e["root"]] = e["label"]
                else:
                    withdrawn.append(dict(task=task, effect=i, root=e["root"], label=e["label"]))
    counts = Counter(roots.values())
    tp,fp = counts["TP"],counts["FP"]
    controls = [d for d in decisions.values() if d["cohort"] == "control"]
    return dict(registry_version=236, TP=tp, FP=fp, Other_TP=counts["Other_TP"], FN=prior["family_targets"]-tp,
                precision=tp/(tp+fp) if tp+fp else None, recall=tp/prior["family_targets"],withdrawn=withdrawn,
                retained_roots=roots,control_alerts=sum(bool(d["retained_effects"]) for d in controls),entries=decisions)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action",choices=("freeze","run","verify"))
    action = ap.parse_args().action
    rows = jobs()
    cfg = config(rows)
    if action == "freeze":
        api.write_once(HERE / "manifest.json",cfg)
    else:
        if cfg != api.read(HERE / "manifest.json"):
            raise ValueError("Configuration diverged")
        if action == "run":
            directory = HERE / "receipts"
            directory.mkdir(exist_ok=True)
            with (directory / ".lock").open("a") as fd:
                fcntl.flock(fd, fcntl.LOCK_EX)
                result = score(rows,True)
            print(Counter(c["status"] for d in result["entries"].values() for c in d["checks"]))
        else:
            print(json.dumps(score(rows,False),indent=2,ensure_ascii=False))
