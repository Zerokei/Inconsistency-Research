"""全库先冻结入口，再以独立参照配对。旧队列只由独立的评估脚本读取。"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile, copytree
import subprocess
from tempfile import TemporaryDirectory
from runpy import run_path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / "203-guarded-write-pair-volume"
PREV = HERE.parent / "234-a-first-pair-replay"


def read(path):
    return json.loads(path.read_bytes())


def verify_bytes(data, digest):
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch, expected {digest}")


def write_data(path, data):
    payload = (json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    if path.suffix == ".gz":
        payload = gzip.compress(payload, mtime=0)
    with path.open("xb") as target:
        target.write(payload)


def prepare(folder, batches, legacy, prev):
    native_facts = prev["helpers"](folder)
    legacy_detector = legacy["legacy_copy"](folder / "legacy")
    legacy_exp = legacy_detector.parents[1]
    legacy_facts = copytree(native_facts, legacy_exp / "facts")
    legacy_entry = legacy_exp / PREV.name / "detect.cjs"
    legacy_entry.parent.mkdir()
    copyfile(PREV / "detect.cjs", legacy_entry)
    for batch in batches:
        bundle = folder / batch["key"]
        bundle.mkdir()
        assert sha256(legacy["serialized"](batch["units"])).hexdigest() == batch["key"]
        for spec, origin in zip(batch["units"], batch["origins"], strict=True):
            raw = (ROOT / origin).read_bytes()
            legacy["validate"](spec, raw)
            (bundle / spec["path"]).write_bytes(raw)
        (bundle / "units.json").write_bytes(legacy["serialized"](batch["units"]))
    return [(PREV / "detect.cjs", native_facts), (legacy_entry, legacy_facts)]


def stage_run(stage, folder, key, implementations):
    bundle = folder / key
    seed_file = bundle / "seeds.json"
    for attempt, (detector, facts) in enumerate(implementations):
        command = ["node", str(detector), stage, str(bundle), str(facts)]
        if stage == "pairs":
            command.append(str(seed_file))
        response = subprocess.run(command, capture_output=True)
        if response.returncode == 0:
            groups = json.loads(response.stdout)
            if stage == "seeds":
                seed_file.write_bytes(response.stdout)
            return {"legacy_retry": bool(attempt), "groups": groups}
        has_legacy_var = any(b"var " in (bundle / s["path"]).read_bytes() for s in read(bundle / "units.json"))
        if attempt or not has_legacy_var:
            raise RuntimeError(f"{stage} {key}: {response.stderr.decode()[-3500:]}")
    raise AssertionError(key)


def run(out, workers):
    spec = read(HERE / "manifest.json")
    for path, digest in spec["input_sha256"].items():
        verify_bytes((ROOT / path).read_bytes(), digest)
    scope = read(BASE / "manifest.json")
    verify_bytes(gzip.decompress((BASE / "registry.json.gz").read_bytes()), spec["registry_sha256"])
    for path, digest in scope["detector_hashes"].items():
        verify_bytes((ROOT / path).read_bytes(), digest)
    batches = scope["bundles"]
    legacy, prev = run_path(str(BASE / "run.py")), run_path(str(PREV / "run.py"))
    with TemporaryDirectory() as tmp, ThreadPoolExecutor(max_workers=workers) as pool:
        folder = Path(tmp)
        implementations = prepare(folder, batches, legacy, prev)
        for stage in ("seeds", "pairs"):
            jobs = {pool.submit(stage_run, stage, folder, b["key"], implementations): b["key"] for b in batches}
            result = {}
            for i, job in enumerate(as_completed(jobs), 1):
                result[jobs[job]] = job.result()
                if i % 20 == 0 or i == len(jobs):
                    print(f"{stage} {i}/{len(jobs)}", flush=True)
            ordered = {b["key"]: result[b["key"]] for b in batches}
            write_data(out / f"{stage}.json.gz", ordered)
            if stage == "seeds":
                print("frozen A:", sum(len(c["seeds"]) for item in ordered.values() for c in item["groups"]), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True, help="New result directory")
    cli.add_argument("--workers", type=int, default=4)
    args = cli.parse_args()
    args.out.mkdir(exist_ok=True)
    if any(args.out.iterdir()):
        cli.error("--out must be empty")
    run(args.out, args.workers)
