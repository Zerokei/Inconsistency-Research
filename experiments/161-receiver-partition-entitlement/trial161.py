"""Paired review and two contrast cases on the same frozen membership."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from runpy import run_path
from rights import HERE, api, prepare, review

PRIOR = HERE.parent / "159-receiver-storage-partition"
parent = run_path(str(PRIOR / "trial.py"))
ROOT = HERE.parents[1]


def samples():
    rows = parent["jobs"]()
    for row in api.read(HERE / "fixtures.json"):
        rows.append(("fixture", row["packet"], dict(answer=row["primary"],request_sha256=None), row["proof"]))
    return rows


def manifest(rows):
    base = api.read(PRIOR / "manifest.json")
    paths = [PRIOR / "manifest.json", PRIOR / "certificates.json", PRIOR / "apply.py", PRIOR / "trial.py",
             HERE / "controls.cjs", HERE / "fixtures.json", HERE / "rights.py", HERE / "trial161.py", HERE / "prompt.txt"]
    requests = {}
    for group,packet,receipt,proof in rows:
        prepared = prepare(packet,receipt["answer"],proof)
        requests[packet["id"]] = dict(cohort=group,primary=receipt["request_sha256"],review=api.sha(prepared[0]) if prepared else None)
    fixtures = api.read(HERE / "fixtures.json")
    return dict(experiment=161,registry_version=236,registry_sha256=base["registry_sha256"],registry_snapshot=base["registry_snapshot"],
                source_inventory=base["source_inventory"],targets=base["targets"],question="固定写分区后，额外核实谁采信所写记录，能否区分名义限制和业务权益？",
                selection="沿用 159 全部 39 项。另有一对本地生成的同源码对照，只替换读取第一层键的主体，给定相同的测试命题，单独评估复核器。",
                policy="两次裁决的 basis 都在 isolated、declaration_only 中才撤回初判。只有两个 isolated 才排除，其他撤回列为待证。任何技术失败、有独立权益、未决或分歧均保留初报。",
                budget="每份有证书且有确认效果的真实包和两个构造对照各两次；gpt-6-luna/high/10k，同请求，不按语义重试。",
                scoring="冻结 149 已报效果与根因。各自统计项目外七对照及两项源码差分测试；构造样本不能补足真实项目外阳性。",
                fixture_expectations={fixtures[0]["source_sha256"]:"withdraw",fixtures[1]["source_sha256"]:"affirm_effective_both"},
                hashes={str(p.relative_to(ROOT)):api.sha(p.read_bytes()) for p in paths},requests=requests)


def execute(row, live):
    cohort,p,receipt,proof = row
    result,checks = review(p,receipt["answer"],proof,HERE,live)
    return dict(task=p["id"],cohort=cohort,checks=checks,
                verdicts=[e["verdict"] for e in result["effects"]])


def evaluate(rows, reports, cfg):
    truth = api.read(parent["BASE"] / "results.json")
    reference = {r["task_id"]:r for r in truth["entries"]}
    retained, withdrawn, fixture_results = {}, [], {}
    control_alerts = 0
    status = Counter()
    for (cohort,p,receipt,_),r in zip(rows,reports,strict=True):
        task = p["id"]
        if r["task"] != task:
            raise ValueError("Entry mismatch")
        status.update(c["status"] for c in r["checks"])
        if cohort == "fixture":
            judgments = [c.get("answer",{}).get("p0",{}).get("basis") for c in r["checks"]]
            expectation = cfg["fixture_expectations"][task]
            passed = r["verdicts"] != ["confirmed"] if expectation == "withdraw" else judgments == ["effective","effective"]
            fixture_results[task] = dict(expectation=expectation,bases=judgments,passed=passed)
        elif cohort == "control":
            control_alerts += "confirmed" in r["verdicts"]
        else:
            entry = reference[task]
            if entry["request_sha256"] != receipt["request_sha256"]:
                raise ValueError("Unexpected first pass")
            for i,(effect,actual,verdict) in enumerate(zip(entry["effects"],receipt["answer"]["effects"],r["verdicts"],strict=True)):
                if (effect["effect"],effect["verdict"]) != (actual["effect"],actual["verdict"]):
                    raise ValueError("Changed original claim")
                if actual["verdict"] == "confirmed":
                    if verdict == "confirmed":
                        retained[effect["root"]] = effect["label"]
                    else:
                        withdrawn.append(dict(task=task,index=i,root=effect["root"],label=effect["label"],verdict=verdict))
    counts = Counter(retained.values())
    tp,fp = counts["TP"],counts["FP"]
    return dict(registry_version=236,TP=tp,FP=fp,Other_TP=counts["Other_TP"],FN=truth["family_targets"]-tp,
                precision=tp/(tp+fp) if tp+fp else None,recall=tp/truth["family_targets"],withdrawn=withdrawn,
                retained_roots=retained,control_alerts=control_alerts,fixture_results=fixture_results,status=status,reports=reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("freeze","run","verify"))
    args = parser.parse_args()
    rows = samples()
    cfg = manifest(rows)
    if args.action == "freeze":
        api.write_once(HERE / "manifest.json",cfg)
    else:
        if cfg != api.read(HERE / "manifest.json"):
            raise ValueError("Frozen input mismatch")
        if args.action == "run":
            directory = HERE / "receipts"
            directory.mkdir(exist_ok=True)
            with (directory / ".lock").open("a") as fd, ThreadPoolExecutor(max_workers=3) as pool:
                fcntl.flock(fd,fcntl.LOCK_EX)
                reports = list(pool.map(lambda row: execute(row,True),rows))
            print(evaluate(rows,reports,cfg)["status"])
        else:
            print(json.dumps(evaluate(rows,[execute(row,False) for row in rows],cfg),indent=2,ensure_ascii=False))
