"""Apply the sealed source-context plan and synchronize through the workbench."""

from pathlib import Path
import hashlib
import json
import os
import subprocess

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(base):
    return {str(p.relative_to(ROOT)): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(base.rglob("*")) if p.is_file()}


assert not (RUN / "applied.json").exists(), "applied run is frozen"
baseline = json.loads((RUN / "baseline.json").read_text())
plan = json.loads((RUN / "plan.json").read_text())
assert inventory(ROOT / "datasets") == baseline["datasets"], "dataset parent changed"
assert inventory(ROOT / "misc/fixed-review/2026-10-29") == baseline["frozen_review"]
for case in plan["cases"]:
    assert sha(RUN / "cases" / case["case_id"] / "analysis.json") == case["analysis_sha256"]
for item in plan["writes"]:
    assert sha(RUN / "prepared" / item["path"]) == item["sha256"]
    assert not (ROOT / item["path"]).exists() if item["new"] else item["path"].endswith("/description/assets/fixed-version.json")
for item in plan["writes"]:
    target = ROOT / item["path"]
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".fixed-context-tmp")
    assert not temporary.exists()
    temporary.write_bytes((RUN / "prepared" / item["path"]).read_bytes())
    temporary.replace(target)
command = ["uv", "run", "--offline", "--no-sync", "python", "misc/dataset-workbench/workbench.py", "sync-fixed"]
for case in plan["cases"]:
    command.extend(["--case", case["case_id"]])
environment = dict(os.environ)
environment["UV_CACHE_DIR"] = "/private/tmp/inconsistency-uv-cache"
result = subprocess.run(command, cwd=ROOT, env=environment, capture_output=True, text=True)
journal = {"plan_sha256": sha(RUN / "plan.json"), "returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr, "manifest_sha256": sha(ROOT / "datasets/manifest.json")}
(RUN / "sync-result.json").write_text(json.dumps(journal, ensure_ascii=False, indent=2) + "\n")
print(result.stdout, end="")
if result.stderr:
    print(result.stderr, end="")
assert result.returncode == 0, "sync failed; retain authoring run and inspect before further writes"
