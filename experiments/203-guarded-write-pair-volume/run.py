"""Measure the frozen experiment 202 CLI, with an explicit optional legacy-AST retry."""
import argparse
import gzip
import hashlib
import json
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
from source_target_scope import require_scope_coverage

DETECTOR = ROOT / "experiments/202-intercontract-guarded-writes/detect.cjs"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def serialized(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n").encode()


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())
    Path(temp.name).replace(path)


def validate(spec, content):
    assert digest(content) == spec["sha256"]
    require_scope_coverage(content, spec["target_scope"])
    assert not {"test", "tests", "mock", "mocks", "poc"}.intersection(Path(spec["unit"].lower()).parts)


def freeze():
    path = HERE / "manifest.json"
    assert not path.exists()
    raw = (ROOT / "datasets/manifest.json").read_bytes()
    reg = json.loads(raw)
    groups, exclusions = {}, []
    for case in reg["cases"]:
        if not case["directory"].startswith("datasets/test_cases/"):
            continue
        specs, origins = [], []
        for f in case["source_files"]:
            flags = set(f.get("source_flags", [])) | {f.get("source_provenance")}
            if flags.intersection({"public-reproduction", "reconstructed", "report-excerpt", "mock", "test"}):
                exclusions.append(dict(case=case["case_id"], path=f["path"], provenance=f["source_provenance"]))
                continue
            i = len(specs) + 1
            unit = Path(f["path"]).relative_to(Path(case["directory"]) / "buggy").as_posix()
            spec = dict(path=f"u{i:03d}", unit=unit, sha256=f["sha256"], target_scope=f.get("target_scope"))
            validate(spec, (ROOT / f["path"]).read_bytes())
            specs.append(spec)
            origins.append(f["path"])
        assert specs, case["case_id"]
        key = digest(serialized(specs))
        if key not in groups:
            groups[key] = dict(key=key, units=specs, origins=origins, cases=[])
        groups[key]["cases"].append(case["case_id"])
    (HERE / "registry.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    parent = read(DETECTOR.parent / "lock.json")
    code = {f: h for f, h in parent.items() if f.endswith(".cjs")}
    write(path, dict(registry_version=reg["registry_version"], registry_sha256=digest(raw),
                     selection="Registered production test_cases buggy sources, one complete bundle per case; exact neutral input deduplication",
                     unit="One unordered candidate pair per eligible runtime in a bundle. K per runtime.",
                     budget="Full static list, top 1 and 2; no network, no model calls", model=None, prompt=None, excluded_files=exclusions,
                     detector_hashes=code, bundles=list(groups.values())))


def legacy_copy(folder):
    # Compatibility for Solidity 0.4.x "var": the AST has an inferred type but no typeName node.
    sources = read(HERE / "manifest.json")["detector_hashes"]
    for rel, sha in sources.items():
        data = (ROOT / rel).read_bytes()
        assert digest(data) == sha
        if rel.endswith("/graph.cjs"):
            needle = b"types.set(d.name,text(m.view,d.typeName))"
            assert data.count(needle) == 1
            data = data.replace(needle, b"types.set(d.name,d.typeName ? text(m.view,d.typeName) : d.typeDescriptions?.typeString || '')")
        dest = folder / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    for name in ["16-gt-evidence-sufficiency-audit", "17-generic-expansion-validation"]:
        (folder / "experiments" / name).symlink_to(ROOT / "experiments" / name, target_is_directory=True)
    return folder / DETECTOR.relative_to(ROOT)


def scan(batch, retry_legacy=False, verify=False):
    key = batch["key"]
    receipt = HERE / "receipts" / (key + ".json")
    if not verify and receipt.exists() and read(receipt)["status"] == "ok":
        return "cached"
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "units.json").write_bytes(serialized(batch["units"]))
        for spec, origin in zip(batch["units"], batch["origins"], strict=True):
            data = (ROOT / origin).read_bytes()
            validate(spec, data)
            (folder / spec["path"]).write_bytes(data)
        result = subprocess.run(["node", str(DETECTOR), str(folder)], capture_output=True)
        compatibility = None
        if result.returncode and retry_legacy and any(b"var " in (folder / s["path"]).read_bytes() for s in batch["units"]):
            native_returncode = result.returncode
            with TemporaryDirectory() as stage:
                result = subprocess.run(["node", str(legacy_copy(Path(stage))), str(folder)], capture_output=True)
            compatibility = dict(kind="legacy-var-inferred-type", native_returncode=native_returncode)
    if verify:
        frozen = read(receipt)
        assert result.returncode == 0 and frozen["status"] == "ok", key
        assert digest(result.stdout) == frozen["output_sha256"], key
        assert compatibility == frozen.get("compatibility"), key
        return "verified"
    if result.returncode:
        log = HERE / "errors"
        log.mkdir(exist_ok=True)
        (log / (key + ".txt")).write_bytes(result.stderr[-16000:])
        write(receipt, dict(status="error", key=key, returncode=result.returncode))
        return "error"
    contracts = []
    for c in json.loads(result.stdout):
        count = len(c["candidates"])
        assert all(row["directions"] for row in c["candidates"])
        contracts.append(dict(name=c["contract"], unit=c["unit"], start=c["start"], entries=c["entryCount"],
                              pairs=count, directions=sum(len(r["directions"]) for r in c["candidates"]),
                              kinds=dict(Counter(r["kind"] for r in c["candidates"])),
                              syntax_only=any("type information unavailable" in s for s in c["unresolvedCalls"]),
                              unresolved_calls=len(c["unresolvedCalls"])))
    write(receipt, dict(status="ok", key=key, output_sha256=digest(result.stdout), contracts=contracts, compatibility=compatibility))
    return "ok"


def needs_replay(batch):
    receipt = read(HERE / "receipts" / (batch["key"] + ".json"))
    return receipt.get("compatibility") or any(c["pairs"] for c in receipt["contracts"])


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--freeze", action="store_true")
    cli.add_argument("--workers", type=int, default=4)
    cli.add_argument("--retry-legacy", action="store_true")
    cli.add_argument("--verify", choices=["positive-and-legacy", "all"],
                     help="read-only replay against the frozen output hashes")
    args = cli.parse_args()
    if args.freeze:
        freeze()
    manifest = read(HERE / "manifest.json")
    assert digest(gzip.decompress((HERE / "registry.json.gz").read_bytes())) == manifest["registry_sha256"]
    for file, h in manifest["detector_hashes"].items():
        assert digest((ROOT / file).read_bytes()) == h, file
    batches = manifest["bundles"]
    if args.verify == "positive-and-legacy":
        batches = [b for b in batches if needs_replay(b)]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(scan, b, args.retry_legacy, bool(args.verify)) for b in batches]
        for i, f in enumerate(as_completed(futures), 1):
            status = f.result()
            if i % 10 == 0 or i == len(batches) or status == "error":
                print(i, "/", len(batches), status, flush=True)


if __name__ == "__main__":
    main()
