"""Review frozen candidates through Scanner's normal gates. Only --live can contact a provider."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import json
from pathlib import Path
import sys
from threading import Lock

from prepare import BASE, EX, HERE, ROOT, canonical, digest, packet, read, save
from scanner import review as engine
from scanner.routing_review import request_bytes

OLD = EX / "283-scanner-r405-evaluation"
sys.path.insert(0, str(OLD))
from transport import submit

CACHE = HERE / "receipts"
LEDGER = HERE / "requests"
STOP_ERRORS = {401, 402, 403, 404, 429}


def execute(live):
    manifest = read(HERE / "manifest.json")
    for name, sha in manifest["sha256"].items():
        if digest((ROOT / name).read_bytes()) != sha:
            raise ValueError(f"冻结材料指纹不符 {name}")
    cohort = read(HERE / "cohort.json")
    tasks = sorted({i for r in cohort.values() for i in r["packets"]})
    assert len(tasks) == manifest["packets"]
    if live:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    old_index = read(OLD / "historical-receipts.json")
    original = engine.ask
    register = Lock()
    locks, attempted, stopped = {}, {}, set()
    seen = {"decider": set(), "taint": set()}

    def ask(stage, body, cache, online):
        raw = request_bytes(stage, body)
        wire, identity = digest(raw), digest(canonical(body))
        path = Path(identity) / (wire + ".json")
        log_file = LEDGER / (wire + ".json")
        with register:
            lock = locks.setdefault(wire, Lock())
            seen[stage].add(wire)
            if len(seen[stage]) > manifest["limits"][stage]:
                raise ValueError("超过冻结队列的阶段预算")
        with lock:
            value, meta = original(stage, body, cache, False)
            if value is not None:
                if not log_file.is_file():
                    raise RuntimeError("发现缺少来源记录的本地回执 " + wire)
                return value, meta
            for prev in (BASE / "receipts", OLD / "receipts", OLD / "retry-receipts"):
                candidate = prev / path
                value = engine.cached(candidate, body, wire)
                if value is not None:
                    engine.atomic(cache / path, candidate.read_bytes())
                    save(log_file, dict(stage=stage, wire=wire, origin=str(candidate.relative_to(ROOT)),
                                        origin_sha256=digest(candidate.read_bytes()), receipt=str(path)))
                    return original(stage, body, cache, False)
            for name in old_index.get(wire, []):
                source = ROOT / name
                if not source.is_file():
                    continue
                try:
                    engine.import_receipt(cache, raw, read(source))
                except (KeyError, TypeError, ValueError):
                    continue
                value = engine.cached(cache / path, body, wire)
                if value is not None:
                    save(log_file, dict(stage=stage, wire=wire, origin=name, origin_sha256=digest(source.read_bytes()), receipt=str(path)))
                    return original(stage, body, cache, False)
            if not online:
                return None, meta
            with register:
                if wire in attempted:
                    return None, attempted[wire]
                if stage in stopped:
                    return None, dict(meta, status="dispatch_paused")
            value, trail = submit(stage, body, cache, True)
            if trail.get("status") == "awaiting_receipt" and log_file.is_file():
                trail = read(log_file).get("transport", trail)
            save(log_file, dict(stage=stage, wire=wire, origin="294", transport=trail,
                                receipt=str(path) if value is not None else None))
            with register:
                attempted[wire] = trail
                if trail.get("http_status") in STOP_ERRORS or trail.get("status") in {"not_sent", "missing_credentials"}:
                    stopped.add(stage)
            return value, trail

    def review_one(key):
        data = packet(key)
        status, stages, answer = engine.review(data["detector"], data["item"], CACHE, live)
        return key, dict(detector=data["detector"], status=status, stages=stages, answer=answer)

    engine.ask = ask
    results = {}
    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            for future in as_completed([pool.submit(review_one, key) for key in tasks]):
                key, result = future.result()
                results[key] = result
                if live:
                    save(HERE / "outcomes" / (key + ".json"), result)
                print(key[:10], result["detector"], result["status"], flush=True)
    finally:
        engine.ask = original
    results = dict(sorted(results.items()))
    stages = {s: sorted(wires) for s, wires in seen.items()}
    counts = dict(Counter(v["status"] for v in results.values()))
    save(HERE / ("review-results.json" if live else "offline-probe.json"), dict(stages=stages, counts=counts, results=results))
    if live:
        save(HERE / "checkpoint.json", dict(stage="model_review_returned", roots=len(cohort), packets=len(results),
                                             candidate_status=counts, unique_requests={k: len(v) for k, v in stages.items()}))
    print(json.dumps(counts, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="仅为原始请求没有完全相同回执的正常阶段请求服务")
    args = parser.parse_args()
    if (HERE / "verification.json").is_file():
        parser.exit(message="本轮已冻结，使用 verify.py 离线回放已收回执。\n")
    with (HERE / "manifest.json").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        execute(args.live)
