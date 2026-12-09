"""Check the receipt cache, run the two frozen candidates, or replay their actual decisions offline."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EX = HERE.parent
OLD = EX / "283-scanner-r405-evaluation"
CACHE = HERE / "receipts"
CACHES = [EX / d / "receipts" for d in (
    "299-recovered-candidate-review", "294-target-candidate-review", "284-scanner-audit-scope", OLD.name
)] + [OLD / "retry-receipts"]


def read(path):
    return json.loads(path.read_bytes())


def comparable(result):
    keys = ("stage", "request_sha256", "cache_key", "model", "choice", "gate", "reasoning", "max_output_tokens")
    return result["status"], result["answer"], [{k: s[k] for k in keys if k in s} for s in result["stages"]]


def run(plan, live, verify):
    from scanner import review as engine
    from scanner.routing_review import request_bytes
    from scanner.source import canonical, digest
    from prepare import check_files, save
    from src.detection.taint_budget import check_request

    check_files(plan["sha256"])
    if live:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    sys.path.insert(0, str(OLD))
    from transport import submit

    histories = {} if verify else read(OLD / "historical-receipts.json")
    allowed = {wire: stage for c in plan["candidates"] for stage, wire in c["requests"].items()}
    assert len(allowed) == plan["limits"]["taint"] + plan["limits"]["decider"] == 3
    original = engine.ask

    def ask(stage, body, cache, online):
        raw = request_bytes(stage, body)
        wire = digest(raw)
        if allowed.get(wire) != stage:
            raise RuntimeError("请求不在冻结范围内")
        if stage == "taint":
            check_request(raw, wire)
        relative = Path(digest(canonical(body))) / (wire + ".json")
        journal = HERE / "requests" / (wire + ".json")
        response, log = original(stage, body, cache, False)
        if response is not None:
            entry = read(journal)
            assert entry["wire"] == wire and entry["stage"] == stage
            assert entry["sha256"] == digest((cache / relative).read_bytes())
            return response, log
        if verify:
            raise RuntimeError("核验缺少回执 " + wire)
        for directory in CACHES:
            source = directory / relative
            if engine.cached(source, body, wire) is not None:
                engine.atomic(cache / relative, source.read_bytes())
                save(journal, dict(wire=wire, stage=stage, origin=str(source.relative_to(ROOT)), sha256=digest(source.read_bytes())))
                return original(stage, body, cache, False)
        for name in histories.get(wire, []):
            source = ROOT / name
            if source.is_file():
                local = engine.import_receipt(cache, raw, read(source))
                save(journal, dict(wire=wire, stage=stage, origin=name, sha256=digest(local.read_bytes())))
                return original(stage, body, cache, False)
        if not online:
            return None, log
        # An ambiguous upload keeps a pending receipt. A verified pre-upload failure is safe to resume.
        if journal.exists():
            prior = read(journal).get("transport", {})
            if prior.get("status") not in {"not_sent", "missing_credentials"}:
                return None, prior
        response, log = submit(stage, body, cache, True)
        save(journal, dict(wire=wire, stage=stage, origin="live", transport=log,
                           sha256=digest((cache / relative).read_bytes()) if response is not None else None))
        return response, log

    def execute(candidate):
        family = candidate["detector"]
        item = json.loads(gzip.decompress((ROOT / candidate["packet"]).read_bytes()))
        assert item["review_task_id"] == candidate["task_id"] and item["downstream"]["complete"]
        status, stages, answer = engine.review(family, item, CACHE, live)
        assert stages and stages[0]["stage"] == candidate["first_stage"]
        for step in stages:
            assert step["request_sha256"] == candidate["requests"][step["stage"]]
        result = dict(root=candidate["root"], detector=family, status=status, stages=stages, answer=answer)
        saved = HERE / "outcomes" / (family + ".json")
        if verify:
            assert comparable(result) == comparable(read(saved)), family
        elif live:
            if saved.exists() and read(saved)["status"] in {"confirmed", "excluded", "unresolved", "filtered_decider"}:
                assert comparable(result) == comparable(read(saved)), family
            else:
                save(saved, result)
        print(f"{family} {status}", flush=True)
        return result

    engine.ask = ask
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(execute, plan["candidates"]))
    finally:
        engine.ask = original
    complete = sum(all((CACHE / s["cache_key"] / (s["request_sha256"] + ".json")).is_file()
                       for s in r["stages"]) for r in results)
    if verify:
        assert complete == len(results)
    elif live:
        save(HERE / "checkpoint.json", dict(stage="receipts_collected" if complete == 2 else "review_in_progress",
             candidates=2, reviewed=complete, statuses={r["detector"]: r["status"] for r in results}))
    else:
        save(HERE / "cache-probe.json", results)
    return complete


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if not args.verify and (HERE / "results.json").exists():
        cli.error("本轮已结束，使用 --verify")
    with (HERE / "manifest.json").open("rb") as lock, TemporaryDirectory() as temp:
        fcntl.flock(lock, (fcntl.LOCK_SH if args.verify else fcntl.LOCK_EX) | fcntl.LOCK_NB)
        manifest = json.load(lock)
        archive = ROOT / manifest["scanner_archive"]
        assert sha256(archive.read_bytes()).hexdigest() == manifest["sha256"][manifest["scanner_archive"]]
        with ZipFile(archive) as bundle:
            bundle.extractall(temp)
        sys.path.insert(0, temp)
        from scanner import review
        assert Path(review.__file__).resolve().is_relative_to(Path(temp).resolve())
        completed = run(manifest, args.live, args.verify)
        if args.live and completed != len(manifest["candidates"]):
            raise SystemExit(2)
