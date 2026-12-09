"""Paired offline project scans with the published, hash-checked scenario as the only intervention."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
BASE = EX / "325-direct-root-baseline"
PREVIOUS = EX / "327-redeemable-account-use"
sys.path[:0] = [str(EX / "324-scanner-authorization-graph"), str(ROOT / "Scanner")]
from run_scope import PANEL, materialize
from scanner.instance_state import load_state
from scanner.review import import_receipt
from scanner.source import read_project


def read(path):
    return json.loads(path.read_bytes())


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def inventory():
    review = read(BASE / "review.json")
    roots = read(BASE / "results.json")["roots"]
    output = {}
    for row in roots:
        key = row["root"]
        if review.get(key, [None])[0] != "跨合约关系":
            continue
        cases = {f.split("/")[0] for f in row["findings"]}
        folder = ROOT / "datasets/test_cases"
        candidates = sorted(p for case in cases for p in
                            (folder / case / "description/assets/audit-fixtures").glob("*.json"))
        fixtures = [str(p.relative_to(ROOT)) for p in candidates
                    if read(p).get("schema") == "scanner-instance-state/v1"]
        output[key] = dict(findings=row["findings"], scenarios=row["scenarios"], fixtures=fixtures)
    return output


def scan_pair(job, fixture, directory):
    directory.mkdir()
    spec = read(fixture)
    with TemporaryDirectory() as temp:
        work = Path(temp)
        cache = work / "cache"
        source, compiler = materialize(job, work, cache)
        for ref in spec["evidence"].values():
            rel = Path(ref["path"])
            dest = source / rel
            assert not rel.is_absolute() and ".." not in rel.parts and not dest.exists()
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(fixture.parent / rel, dest)
        for key, body in read(PANEL / "requests.json").items():
            raw = (json.dumps(body, ensure_ascii=False, indent=2) + "\n").encode()
            import_receipt(cache, raw, read(PANEL / "receipts" / (key + ".json")))
        config = work / "config.json"
        source, files, settings, _ = read_project(source, config)
        state = load_state(fixture, source, files, settings, str(compiler))
        bindings = state.downstream_bindings()
        assert len(bindings["reads"]) == len(state.facts)
        assert all(r["status"] == "known" for r in bindings["reads"])
        controls = []
        for fact in spec["facts"]:
            args = fact.get("arguments", [])
            if len(args) == 2 and args[0] != args[1]:
                for altered in (args[::-1], [args[0], args[0]]):
                    result = state.read(fact["instance"], fact["kind"], fact["member"], altered)
                    controls.append(dict(arguments=altered, result=result))
        (directory / "state.json").write_text(json.dumps(dict(bindings=bindings, controls=controls), indent=2))
        for mode in ("source", "scenario"):
            cmd = [sys.executable, "-m", "scanner", "scan", str(source), "--config", str(config),
                   "--solc-js", str(compiler), "--detectors", "C1,C2,E1,E2,E3",
                   "--cache", str(cache), "--output", str(directory / mode)]
            if mode == "scenario":
                cmd.extend(["--instance-state", str(fixture)])
            proc = subprocess.run(cmd, cwd=ROOT / "Scanner", capture_output=True, text=True)
            if proc.returncode not in (0, 2) or not (directory / mode / "authorization-graphs.json").exists():
                raise RuntimeError(f"{job} / {mode}: {proc.stderr[-2000:]} {proc.stdout[-2000:]}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path, help="new directory for six raw CLI runs")
    dest = parser.parse_args().directory.resolve()
    dest.mkdir(exist_ok=False)
    jobs = [(job, ROOT / f, dest / job) for item in inventory().values() for f in item["fixtures"]
            for job in item["scenarios"]]
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda args: scan_pair(*args), jobs))


if __name__ == "__main__":
    main()
