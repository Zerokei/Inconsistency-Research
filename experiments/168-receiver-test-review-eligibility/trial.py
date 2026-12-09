"""Apply the existing observation prerequisite before requesting a paired review."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
P165 = HERE.parent / "165-receiver-duty-scope"
sys.path.insert(0, str(P165))
import trial165 as prior

api = prior.api


def eligible(claims, refs):
    return {k: claim for k, claim in claims.items() if k.startswith("d") or refs[k]}


def select(row, facts):
    group, packet, primary, _, tests, claims, _ = row
    context = prior.rule.context(packet, tests, claims, facts)
    selected = eligible(claims, context[2]) if context else {}
    body = prior.prepare(packet, tests, selected, facts)
    return dict(cohort=group, primary=primary["request_sha256"], original_keys=list(claims),
                eligible_keys=list(selected), review=api.sha(body) if body else None), selected


def manifest(rows, reads):
    parent = prior.config(rows, reads)
    if parent != api.read(P165 / "manifest.json"):
        raise ValueError("Parent configuration differs")
    files = [HERE / "trial.py", P165 / "manifest.json", P165 / "decisions.json", P165 / "compare.py",
             P165 / "score.py", prior.P164 / "rule.py", prior.P164 / "reads.json"]
    requests = {r[1]["id"]: select(r, reads.get(r[1]["id"], {}))[0] for r in rows}
    return dict(experiment=168, registry_version=parent["registry_version"], registry_sha256=parent["registry_sha256"],
                registry_snapshot=parent["registry_snapshot"], source_inventory=parent["source_inventory"], targets=parent["targets"],
                question="将同字段测试断言的必要条件提前到送审前，可否降低无效请求并重复开发集收益？",
                policy="从同一批 32 项和 7 个对照的 162 状态起步。已确报效果只有具备 165 所需断言才提交。旧待证义务仍全部送审。两次均为新提交，按 165 原判据计分。没有该类证据时保留原状态。另报同回执撤掉最终读取门槛的局部对照。",
                budget="沿用 165 提示词、gpt-6-luna/high/10k；每个符合条件的入口固定独立提交两次。",
                hashes={str(f.relative_to(HERE.parents[1])): api.sha(f.read_bytes()) for f in files}, requests=requests)


def run(row, reads, live):
    group, packet, _, _, tests, _, _ = row
    facts = reads.get(packet["id"], {})
    _, selected = select(row, facts)
    checks = prior.inspect(packet, tests, selected, facts, HERE, live)
    return dict(cohort=group, task=packet["id"], checks=checks, actions=prior.rule.actions(selected, checks),
                unguarded=prior.rule.actions(selected, checks, False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "verify"))
    action = parser.parse_args().action
    rows = prior.p164["prior"]["jobs"]()
    reads = api.read(prior.P164 / "reads.json")
    cfg = manifest(rows, reads)
    if action == "freeze":
        api.write_once(HERE / "manifest.json", cfg)
    elif cfg != api.read(HERE / "manifest.json"):
        raise ValueError("Frozen inputs differ")
    elif action == "run":
        folder = HERE / "receipts"
        folder.mkdir(exist_ok=True)
        with (folder / ".lock").open("a") as lock, ThreadPoolExecutor(max_workers=4) as pool:
            fcntl.flock(lock, fcntl.LOCK_EX)
            output = list(pool.map(lambda row: run(row, reads, True), rows))
        print(Counter(c["status"] for r in output for c in r["checks"]))
    else:
        print(json.dumps([run(row, reads, False) for row in rows], ensure_ascii=False, indent=2))
