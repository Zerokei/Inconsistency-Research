"""Apply only the locally requested fixed derivative, then synchronize metadata."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]
CASE = ROOT / "datasets/test_cases/yaxis-m13"
OLD = "Controller.f745a360.sol"
NEW = "Controller.f745a360.local-allowedvaults-check.sol"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

assert not (RUN / "applied.json").exists()
baseline = json.loads((RUN / "baseline.json").read_text())
assert sha(ROOT / "datasets/manifest.json") == baseline["manifest_sha256"]
assert (CASE / "fixed" / OLD).read_bytes() == (RUN / "before/datasets/test_cases/yaxis-m13/fixed" / OLD).read_bytes()
assert (CASE / "description/assets/fixed-version.json").read_bytes() == (RUN / "before/datasets/test_cases/yaxis-m13/description/assets/fixed-version.json").read_bytes()
assets = CASE / "description/assets/fixed/local-patch-20261030"
assert not assets.exists()
(assets / "upstream").mkdir(parents=True)
shutil.copyfile(CASE / "fixed" / OLD, assets / "upstream" / OLD)
for name in ["setcap-allowedvaults.patch", "local-version.json", "source-context.json"]:
    shutil.copyfile(RUN / "prepared" / name, assets / name)
shutil.copyfile(RUN / "prepared" / NEW, CASE / "fixed" / NEW)
(CASE / "fixed" / OLD).unlink()
shutil.copyfile(RUN / "prepared/fixed-version.json", CASE / "description/assets/fixed-version.json")
result = subprocess.run([sys.executable, str(ROOT / "misc/dataset-workbench/workbench.py"), "sync-fixed", "--case", "yaxis-m13"], cwd=ROOT, capture_output=True, text=True)
(RUN / "sync-result.json").write_text(json.dumps({"returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr}, ensure_ascii=False, indent=2) + "\n")
result.check_returncode()
(RUN / "applied.json").write_text(json.dumps({"case_id": "yaxis-m13", "old_fixed_path": str((CASE / "fixed" / OLD).relative_to(ROOT)), "new_fixed_path": str((CASE / "fixed" / NEW).relative_to(ROOT)), "source_sha256": sha(CASE / "fixed" / NEW), "manifest_sha256": sha(ROOT / "datasets/manifest.json"), "local_provenance": True}, ensure_ascii=False, indent=2) + "\n")
print("Applied local setCap guard and synchronized fixed metadata")
