"""Run the unchanged graph CLI on paper profiles absent from the 336 source-only archive."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import argparse
import gzip
import hashlib
import json
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
BUILD = EX / "313-role-graph-project-solve"
PREVIOUS = EX / "336-authority-source-and-use"
sys.path[:0] = [str(EX / "325-direct-root-baseline"), str(ROOT / "Scanner")]
import scan_missing
from scanner import review
from scanner.authorization.decider import DELIVERY
from scanner.routing_review import request_bytes
from scanner.source import canonical


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def profile_table():
    return {(job, i): p for job, bundle in read(BUILD / "inputs.json.gz").items()
            for i, p in enumerate(bundle["profiles"], 1)}


def archive_key(job, i, archive):
    return job if i == 1 and job in archive else f"{job}--{i}"


def install_receipts():
    requests = [dict(model=review.DEC_MODEL, state=state, questions=DELIVERY)
                for state in read(PREVIOUS / "requests.json")]
    packets = [read(path) for path in (PREVIOUS / "cache").glob("*/*.json")]
    def load(cache, wire, previous):
        for packet in packets:
            key = review.digest(review.canonical(packet["request"]))
            if not (cache / key / (packet["wire_sha256"] + ".json")).is_file():
                body = next(body for body in requests if body == packet["request"])
                review.import_receipt(cache, request_bytes("decider", body), dict(
                    response=packet["response"], request_sha256=packet["wire_sha256"]))
        return review.import_receipt(cache, wire, previous)
    scan_missing.import_receipt = load


def implementation():
    scanner = ROOT / "Scanner/scanner"
    return review.digest(canonical({p.relative_to(scanner).as_posix(): sha(p)
        for p in scanner.rglob("*") if p.is_file() and p.suffix in {".py", ".cjs", ".json", ".txt"}}))


def run(folder, workers):
    manifest = read(HERE / "manifest.json")
    assert implementation() == manifest["implementation_sha256"]
    archive = read(PREVIOUS / "runs.json.gz")
    table = profile_table()
    missing = {f"{job}--{i}": p for (job, i), p in table.items()
               if archive_key(job, i, archive) not in archive}
    assert len(missing) == manifest["new_profiles"]
    install_receipts()
    folder.mkdir(parents=True, exist_ok=True)
    # Complete reports are reusable across a resumed run. The scoring step checks their identity.
    needed = [(name,p) for name,p in missing.items() if not (folder/name/"report.json").is_file()]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(scan_missing.execute, p, folder / name): name for name,p in needed}
        failures = []
        for result in as_completed(futures):
            name = futures[result]
            try:
                result.result()
                print("completed", name, flush=True)
            except Exception as err:
                failures.append((name, str(err)))
        if failures:
            raise RuntimeError(failures)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    run(args.output.resolve(), args.workers)
