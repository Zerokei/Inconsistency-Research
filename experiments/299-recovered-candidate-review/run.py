"""Run the pending registered entries from experiment 295 through Scanner's ordinary review path."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import gzip
import json
from pathlib import Path
import sys
from threading import Lock

HERE = Path(__file__).resolve().parent
EX, ROOT = HERE.parent, HERE.parents[1]
STATIC = EX / "295-project-input-recovery"
PRIOR = EX / "294-target-candidate-review"
BASE = EX / "284-scanner-audit-scope"
LEGACY = EX / "283-scanner-r405-evaluation"
CACHE = HERE / "receipts"
sys.path.insert(0, str(ROOT / "Scanner"))
from scanner import review as engine
from scanner.routing_review import request_bytes
from scanner.source import canonical, digest
sys.path.insert(0, str(LEGACY))
from transport import submit


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    engine.atomic(path, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode())


def fingerprint():
    package = Path(engine.__file__).resolve().parent
    return digest(canonical({p.relative_to(package).as_posix(): digest(p.read_bytes())
                             for p in package.rglob("*") if p.is_file() and p.suffix in {".py", ".cjs", ".json", ".txt"}}))


def select():
    registry_bytes = (ROOT / "datasets/manifest.json").read_bytes()
    registry = json.loads(registry_bytes)
    cases = {r["case_id"]: r for r in registry["cases"]}
    active = read(ROOT / "datasets/cohorts/current.json")
    cohort_path = ROOT / active["cohort"]
    assert digest(cohort_path.read_bytes()) == active["cohort_sha256"]
    included = read(cohort_path)["included"]
    previous = read(PRIOR / "scores.json")["roots"]
    development = read(EX / "285-target-gt-alignment/alignment.json")
    parent = read(STATIC / "manifest.json")
    assert fingerprint() == parent["scanner_sha256"]
    pins = {}

    def pin(path):
        name = path.relative_to(ROOT).as_posix()
        sha = digest(path.read_bytes())
        if name in parent["files_sha256"] and sha != parent["files_sha256"][name]:
            raise ValueError(f"冻结输入不符 {name}")
        pins[name] = sha
        return name

    for path in [STATIC / "manifest.json", STATIC / "results.json", PRIOR / "scores.json", cohort_path,
                 EX / "285-target-gt-alignment/alignment.json"]:
        pin(path)
    tasks, refs = {}, {}
    for group, project in read(STATIC / "results.json")["projects"].items():
        project_pin = parent["projects"][group]["pin"]
        bundle = ROOT / "datasets/scanner_inputs/r405/projects" / project_pin["directory"]
        for match in project["registered_entries"]:
            gt = match["root"]
            if gt not in included or gt in previous:
                continue
            ref, = included[gt]["findings"]
            case, finding = ref.rsplit("/", 1)
            if gt not in refs:
                record = cases[case]
                reference = read(ROOT / record["directory"] / "description/assets/evaluation-reference.json")
                assert digest(canonical(reference)) == record["evaluation_reference"]["sha256"]
                finding_row, = [r for r in reference["findings"] if r["id"] == finding]
                refs[gt] = dict(project=included[gt]["project"], finding=ref,
                                reference_sha256=record["evaluation_reference"]["sha256"],
                                description=finding_row["description"], family_history=development.get(gt, {}).get("development_hits", {}))
            src = STATIC / "reports" / group / (match["report"] + ".gz")
            report = json.loads(gzip.decompress(src.read_bytes()))
            meta = read(bundle / "provenance.json")
            provenance_path = pin(bundle / "provenance.json")
            assert pins[provenance_path] == project_pin["provenance_sha256"]
            assert report["implementation_sha256"] == parent["scanner_sha256"]
            assert report["run_config"]["mode"] == "static_only" and report["compiler"] == match["compiler"]
            assert report["run_config"]["source_selection"]["sha256"] == project["scope_sha256"] == meta["scope_sha256"]
            assert {s["path"]: (s["role"], s["sha256"]) for s in report["sources"]} == {
                p: (s["role"], s["sha256"]) for p,s in meta["sources"].items()}
            family = match["detector"]
            item, = [i for i in report["detectors"][family]["items"]
                     if (i["path"], i["contract"], i["entry"], i["line"]) ==
                        (match["path"], match["contract"], match["entry"], match["line"])]
            assert item["status"] == "static_candidate" and meta["sources"][item["path"]]["role"] == "production"
            key = item["review_task_id"]
            assert key not in tasks
            tasks[key] = dict(root=gt, detector=family, entry=match["entry"], contract=match["contract"], line=match["line"],
                              source=match["path"], source_sha256=meta["sources"][match["path"]]["sha256"],
                              scope_sha256=project["scope_sha256"], report=pin(src),
                              decider="decision" in item and item.get("route") != "taint")
    assert len(refs) == 5 and len(tasks) == 9
    snapshot = HERE / f"registry-r{registry['registry_version']}.json.gz"
    engine.atomic(snapshot, gzip.compress(registry_bytes, mtime=0))
    save(HERE / "references.json", refs)
    save(HERE / "queue.json", tasks)
    for path in [snapshot, HERE/"queue.json", HERE/"references.json"]:
        pin(path)
    families = sorted({r["detector"] for r in tasks.values()})
    save(HERE/"manifest.json", dict(experiment=299, question="实验 295 恢复的生产入口，经正常分流与终审能否确认登记根因？",
         registry_version=registry["registry_version"], registry_snapshot=pin(snapshot), registry_sha256=digest(registry_bytes),
         cohort=active, selection="取 295 的 registered_entries，与当前 included 取交集，扣除 294 已审根因。七月 #117 在 284 已命中，原重复条目 #116 已移除。",
         evaluation="逐效果与当前登记 finding 比对。不同 Detector 或同根因的多个入口只计一次。Vader H-19 单列为非预设目标。",
         scanner_version=parent["scanner"], scanner_sha256=parent["scanner_sha256"], models=engine.model_settings(families, False),
         prompt_source="Scanner/scanner/config；提示及构造器均包含在 scanner_sha256 中。",
         limits=dict(decider=sum(t["decider"] for t in tasks.values()), taint=len(tasks), max_taint_output_tokens=engine.TAINT_MAX_OUTPUT_TOKENS),
         sha256=pins))
    save(HERE/"checkpoint.json", dict(stage="static_queue_frozen", roots=len(refs), candidates=len(tasks), reviewed=0))


def frozen():
    manifest = read(HERE/"manifest.json")
    if fingerprint() != manifest["scanner_sha256"]:
        raise ValueError("Scanner 实现指纹与冻结时不同")
    for name, sha in manifest["sha256"].items():
        if digest((ROOT/name).read_bytes()) != sha:
            raise ValueError("冻结文件指纹不符 " + name)
    return manifest


def run(live=False, verify=False):
    manifest = frozen()
    queue = read(HERE/"queue.json")
    if live:
        from dotenv import load_dotenv
        load_dotenv(ROOT/".env")
    original = engine.ask
    histories = read(LEGACY/"historical-receipts.json")
    caches = [PRIOR/"receipts", BASE/"receipts", LEGACY/"receipts", LEGACY/"retry-receipts"]
    seen = {"decider": set(), "taint": set()}
    locks = {}
    register = Lock()

    def ask(stage, body, cache, online):
        raw = request_bytes(stage, body)
        wire, identity = digest(raw), digest(canonical(body))
        relative = Path(identity) / (wire + ".json")
        receipt = cache / relative
        ledger = HERE / "requests" / (wire + ".json")
        with register:
            lock = locks.setdefault(wire, Lock())
            seen[stage].add(wire)
            if len(seen[stage]) > manifest["limits"][stage]:
                raise ValueError("超过冻结范围的阶段预算")
        with lock:
            value, trail = original(stage, body, cache, False)
            if value is not None:
                if not ledger.exists():
                    raise ValueError("回执缺少来源记录 " + wire)
                return value, trail
            if verify:
                raise ValueError("离线核验缺回执 " + wire)
            for directory in caches:
                prev = directory / relative
                if engine.cached(prev, body, wire) is not None:
                    engine.atomic(receipt, prev.read_bytes())
                    save(ledger, dict(stage=stage, wire=wire, origin=prev.relative_to(ROOT).as_posix(),
                                      origin_sha256=digest(prev.read_bytes()), receipt=relative.as_posix()))
                    return original(stage, body, cache, False)
            for name in histories.get(wire, []):
                old = ROOT/name
                if not old.is_file():
                    continue
                engine.import_receipt(cache, raw, read(old))
                if engine.cached(receipt, body, wire) is not None:
                    save(ledger, dict(stage=stage, wire=wire, origin=name, origin_sha256=digest(old.read_bytes()),
                                      receipt=relative.as_posix()))
                    return original(stage, body, cache, False)
            if not online:
                return None, trail
            value, info = submit(stage, body, cache, True)
            if info.get("status") == "awaiting_receipt" and ledger.exists():
                return value, read(ledger).get("transport", info)
            save(ledger, dict(stage=stage, wire=wire, origin="299", transport=info,
                              receipt=relative.as_posix() if value is not None else None))
            return value, info

    def execute(key):
        anchor = queue[key]
        report = json.loads(gzip.decompress((ROOT/anchor["report"]).read_bytes()))
        family = anchor["detector"]
        item, = [i for i in report["detectors"][family]["items"] if i["review_task_id"] == key]
        status, stages, answer = engine.review(family, item, CACHE, live)
        return key, dict(detector=family, status=status, stages=stages, answer=answer)

    engine.ask = ask
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = dict(pool.map(execute, queue))
    finally:
        engine.ask = original
    routes = {k: sorted(v) for k,v in seen.items()}
    counts = dict(Counter(r["status"] for r in results.values()))
    result = dict(counts=counts, requests=routes, results=results)
    terminal = {"confirmed","excluded","unresolved","review_failed","max_output_tokens","incomplete_response",
                "incomplete_task_context","filtered_decider"}
    available = sum(r["status"] in terminal for r in results.values())
    if verify:
        prior = read(HERE/"outcomes.json")
        assert available == len(queue) and prior["requests"] == routes
        for key, r in results.items():
            saved = prior["results"][key]
            assert (saved["status"],saved["answer"]) == (r["status"],r["answer"])
            fields = ("stage","request_sha256","cache_key","model","choice","gate","status","reason","max_output_tokens","reasoning")
            assert [[s.get(f) for f in fields] for s in saved["stages"]] == [[s.get(f) for f in fields] for s in r["stages"]]
        for stage, wires in routes.items():
            for wire in wires:
                row = read(HERE/"requests"/(wire+".json"))
                assert row["stage"] == stage and row["wire"] == wire and read(CACHE/row["receipt"])["wire_sha256"] == wire
                if row["origin"] != "299":
                    assert digest((ROOT/row["origin"]).read_bytes()) == row["origin_sha256"]
    else:
        save(HERE/("outcomes.json" if live else "cache-probe.json"), result)
        save(HERE/"checkpoint.json", dict(stage="receipts_collected" if available == len(queue) else "review_in_progress",
                                         candidates=len(queue), reviewed=available, counts=counts,
                                         unique_requests={k:len(v) for k,v in seen.items()}))
    print(json.dumps(dict(counts=counts, requests={k:len(v) for k,v in routes.items()}, reviewed=available), ensure_ascii=False))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("prepare","probe","run","verify"))
    cli.add_argument("--live", action="store_true")
    args = cli.parse_args()
    if args.action == "prepare":
        if (HERE/"manifest.json").exists():
            cli.error("输入已冻结")
        select()
    elif args.live != (args.action == "run"):
        cli.error("只有 run --live 会请求模型；离线使用 probe 或 verify")
    else:
        if args.action != "verify" and (HERE/"verification.json").exists():
            cli.error("本轮已冻结，使用 verify")
        with (HERE/"manifest.json").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            run(args.live, verify=args.action=="verify")
