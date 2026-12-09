"""Apply reviewed fixed attachments, then use the canonical workbench sync."""

from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    if (RUN / "applied-plan.json").exists():
        raise SystemExit("This run has already been applied")
    baseline = json.loads((RUN / "baseline.json").read_text())
    assert sha(ROOT / "datasets/manifest.json") == baseline["manifest_sha256"]
    prepared = sorted((RUN / "prepared-scope").glob("*.json"))
    prepared += sorted((RUN / "prepared-chain").glob("*.json"))
    assert prepared
    records = []
    for source in prepared:
        data = json.loads(source.read_text())
        cid = data["case_id"]
        destination = ROOT / "datasets/test_cases" / cid / "description/assets/fixed-version.json"
        before = RUN / "before" / destination.relative_to(ROOT)
        assert destination.read_bytes() == before.read_bytes(), cid
        # A scope/trace follow-up cannot alter the existing source identity.
        original = json.loads(before.read_text())
        assert data["files"][:len(original["files"])] == original["files"], cid
        records.append({"case_id": cid, "path": str(destination.relative_to(ROOT)), "before_sha256": sha(destination), "after_sha256": sha(source)})
    extra_plan = RUN / "additional-files-plan.json"
    additions = json.loads(extra_plan.read_text()) if extra_plan.exists() else []
    for item in additions:
        source = RUN / item["source"]
        destination = ROOT / item["destination"]
        assert not destination.exists(), item["destination"]
        assert sha(source) == item["sha256"]
        assert destination.resolve().is_relative_to(ROOT / "datasets/test_cases")
    for item in additions:
        source = RUN / item["source"]
        destination = ROOT / item["destination"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    for source, item in zip(prepared, records):
        shutil.copyfile(source, ROOT / item["path"])
    command = [sys.executable, str(ROOT / "misc/dataset-workbench/workbench.py"), "sync-fixed"]
    for item in records:
        command.extend(["--case", item["case_id"]])
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    (RUN / "sync-result.json").write_text(json.dumps({"returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr}, ensure_ascii=False, indent=2) + "\n")
    result.check_returncode()
    (RUN / "applied-plan.json").write_text(json.dumps({"attachments": records, "additions": additions}, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"synced_cases": len(records), "new_files": len(additions)}, ensure_ascii=False))
