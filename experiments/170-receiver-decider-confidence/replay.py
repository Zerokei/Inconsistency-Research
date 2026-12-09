"""Retrospective cost of retaining ambiguous historical Decider choices."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EX = HERE.parent
P127 = EX / "127-receiver-manual-audit"
P133 = EX / "133-receiver-evidence-sufficiency"
P134 = EX / "134-receiver-decider-apply"
P167 = EX / "167-receiver-project-source-verdict"
FLOORS = (0, 0.25, 0.5, 0.75, 1)


def read(path):
    return json.loads(path.read_bytes())


def write(name, value):
    with (HERE / name).open("x") as out:
        out.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def inputs():
    routes = read(P133 / "decisions.json")
    baseline = read(P134 / "results.json")
    folders = {"133": P133 / "receipts", "129": EX / "129-post-builder-decider/online-v1/receipts"}
    reviews = [P127 / f"batch-{i}.json" for i in range(1, 5)]
    files = [HERE / "replay.py", *reviews, P133 / "decisions.json", P133 / "manifest.json", P134 / "results.json",
             P167 / "verdict.json"]
    labels = {row["id"]: row["decision"] for file in reviews for row in read(file)}
    deferred = {}
    for row in routes:
        if row["route"] != "defer":
            continue
        task = row["task_id"]
        file = folders[row["source"]] / (task + ".json")
        files.append(file)
        receipt = read(file)
        answer = receipt["response"]["answers"]["route"]
        assert row["packet_complete"] and row["status"] == receipt["status"] == "answered"
        assert receipt["task_id"] == task and row["request_sha256"] == receipt["request_sha256"]
        assert answer["choice"] == row["choice"] and row["choice"] in ("compliant", "out_of_scope")
        assert task not in deferred and 0 <= answer["confidence"] <= 1
        deferred[task] = (answer["confidence"], labels[task])
    assert len(routes) == baseline["primary"] == 87 and len(deferred) == baseline["deferred"] == 55
    assert all(task not in deferred for task in (r["task_id"] for r in baseline["development_gt_in_taint"]))
    cfg = dict(experiment=170, registry_version=baseline["registry_version"], routing_cohort="134: 87 frozen primary tasks",
               source_manifest="../133-receiver-evidence-sufficiency/manifest.json",
               external_registry_version=236, external="167 historical RabbitHole supplemented branch, previously observed",
               question="仅在达到给定置信度时采纳暂缓建议，历史队列会增加多少审查量，新增入口的既有人工判定如何？",
               evaluation="只在固定的 55 个暂缓入口上比较原始 confidence；严格小于阈值才送 Taint。以 127 冻结的 exclude/conditional/retain 描述增加的工作量；人工分组不充当 GT。单独报告已见 RabbitHole 的路由，不选最优阈值。",
               budget="本地重放，0 模型调用。没有新 Taint 裁决，不估计新增报警的 precision 或 recall。",
               thresholds=list(FLOORS), hashes={str(p.relative_to(EX.parent)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
    return cfg, baseline, deferred


def sweep(baseline, deferred):
    rabbit = read(P167 / "verdict.json")
    rows = []
    labels = ("exclude", "conditional", "retain")
    assert set(label for _, label in deferred.values()) == set(labels)
    for floor in FLOORS:
        extra = [task for task, (value, _) in deferred.items() if value < floor]
        counts = Counter(deferred[t][1] for t in extra)
        rows.append(dict(min_defer_confidence=floor, queued=baseline["taint_requests_prepared"] + len(extra),
                         extra=len(extra), extra_by_manual_review={k: counts[k] for k in labels},
                         rabbit_would_queue=rabbit["confidence"] < floor, extra_tasks=sorted(extra)))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "verify"))
    action = parser.parse_args().action
    cfg, base, deferred = inputs()
    if action == "freeze":
        write("manifest.json", cfg)
    elif cfg != read(HERE / "manifest.json"):
        raise ValueError("Frozen inputs differ")
    elif action == "run":
        write("results.json", sweep(base, deferred))
    elif sweep(base, deferred) != read(HERE / "results.json"):
        raise ValueError("Results do not replay")
