"""Measure the downstream stage on the unchanged deferred historical packet."""
import argparse
import fcntl
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
P167 = EX / "167-receiver-project-source-verdict"
sys.path.insert(0, str(EX / "148-receiver-origin-authority"))
from detector import api, decide, make_request


def manifest(packet):
    parent = api.read(P167 / "manifest.json")
    decision = api.read(P167 / "verdict.json")
    if decision["task"] != packet["id"] or decision["route"] != "defer":
        raise ValueError("Expected the previously deferred packet")
    requests = {str(n): api.sha(make_request(packet, n)) for n in (10_000, 20_000)}
    if requests != parent["taint_requests"]:
        raise ValueError("Taint input differs from the pair reserved before the routing result")
    files = [HERE / "trial.py", P167 / "manifest.json", P167 / "verdict.json",
             EX / "166-receiver-project-source-context/target-packets.json",
             EX / "148-receiver-origin-authority/detector.py", EX / "148-receiver-origin-authority/prompt.txt"]
    return dict(experiment=169, registry_version=parent["registry_version"], registry_sha256=parent["registry_sha256"],
                registry_snapshot=parent["registry_snapshot"], source_inventory=parent["source_inventory"],
                question="对已被暂缓的历史阳性保持输入逐字不变，单独测量 Taint 能否确认同一来源授权分支？",
                selection="回顾性单入口诊断，冻结时已知 Decider 漏失。一阶段结果不用于重选输入。",
                evaluation="有效确报需与 160 冻结的 RabbitHole Receipt 分支匹配，需说明其来源限制未在实际生效点执行。其他根因单列。该对照不计入默认链路结果或开发集。",
                budget="复用 167 预登记请求，gpt-6-luna/high/10k 一次，仅在输出截断时补至 20k，无语义重试。",
                task=packet["id"], requests=requests,
                hashes={str(p.relative_to(EX.parent)): api.sha(p.read_bytes()) for p in files})


def run(packet, live):
    checks = []
    for limit in (10_000, 20_000):
        result = decide(packet, make_request(packet, limit), HERE, live)
        checks.append(dict(budget=limit, **result))
        if result["status"] != "incomplete":
            break
        receipt = api.read(HERE / "receipts" / (result["request_sha256"] + "-taint.json"))
        if (receipt.get("response", {}).get("incomplete_details") or {}).get("reason") != "max_output_tokens":
            break
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "verify"))
    action = parser.parse_args().action
    packet, = api.read(EX / "166-receiver-project-source-context/target-packets.json")
    settings = manifest(packet)
    if action == "freeze":
        api.write_once(HERE / "manifest.json", settings)
    elif settings != api.read(HERE / "manifest.json"):
        raise ValueError("Frozen inputs differ")
    elif action == "run":
        folder = HERE / "receipts"
        folder.mkdir(exist_ok=True)
        with (folder / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            print([c["status"] for c in run(packet, True)])
    else:
        print(json.dumps(run(packet, False), ensure_ascii=False, indent=2))
