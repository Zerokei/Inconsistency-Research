"""Compare the optional source-bound C1 instance fixture through the public CLI."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE))
from scanner.review import import_receipt, load, request_bytes, taint_request


def verify(repository):
    source = "buggy/JoinFactory.sol"
    case = repository / "datasets/test_cases/yield-m7"
    experiment = next((repository / "experiments").glob("108-*"))
    manifest = json.loads((experiment / "manifest.json").read_bytes())
    key, = (k for k, row in json.loads((experiment / "assembly.json").read_bytes()).items()
            if row["mode"] == "synthetic_binding_and_resolved_source")
    fixture_path, expected_hash = next(iter(manifest["fixture_files"].items()))
    assert sha256((repository / fixture_path).read_bytes()).hexdigest() == expected_hash
    spec = manifest["source_files"][(case / source).relative_to(repository).as_posix()]
    task = json.loads((experiment / "inputs.json").read_bytes())[key]
    raw = request_bytes("taint", taint_request("C1", task, load("C1.json")))
    receipt = json.loads((experiment / "receipts" / (key + ".json")).read_bytes())
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        import_receipt(folder / "cache", raw, receipt)
        config = folder / "config.json"
        config.write_text(json.dumps({"production": [source], "dependency_only_sections": {
            source: [dict(s, sha256=spec["sha256"]) for s in spec["target_scope"]["dependency_only_sections"]]}}))
        run = subprocess.run([sys.executable, "-m", "scanner", "scan", str(case), "--detectors", "C1",
                              "--audit-fixture", str(repository / fixture_path), "--config", str(config),
                              "--output", str(folder / "run"), "--cache", str(folder / "cache"), "--replay-frozen"], cwd=PACKAGE)
        assert run.returncode in {0, 2}
        report = json.loads((folder / "run/report.json").read_bytes())
        entry, = (item for item in report["detectors"]["C1"]["items"] if item["line"] == 5968)
        assert entry["instance_context"][0]["status"] == "resolved", entry.get("instance_context")
        assert entry["task"] == task
        assert entry["stages"][-1]["source"] == "cache"
        assert entry["citations"] and all(ref["resolution"]=="resolved" and
            ref["locations"][0]["path"]==source and ref["locations"][0]["sha256"]==spec["sha256"]
            for ref in entry["citations"])
        return {"entry_line":entry["line"], "request_sha256":entry["stages"][-1]["request_sha256"],
                "status":entry["status"], "resolved_citations":len(entry["citations"]), "fixture_sha256":expected_hash}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("repository", type=Path)
    args = cli.parse_args()
    print(json.dumps(verify(args.repository.resolve()), ensure_ascii=False))
