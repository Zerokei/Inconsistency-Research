"""Capture current PoolTogether sources before supplementing remediation callers."""
from pathlib import Path
import hashlib
import json
import shutil

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]
CID = "pooltogether-prize-m6"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def inventory(folder):
    return {str(p.relative_to(ROOT)): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(folder.rglob("*")) if p.is_file()}

assert not (RUN / "baseline.json").exists()
manifest = json.loads((ROOT / "datasets/manifest.json").read_text())
matches = [row for row in manifest["cases"] if row["case_id"] == CID and row["dataset"] == "Code4rena"]
assert len(matches) == 1
row = matches[0]
assert row["audit"] == "Code4rena/pt-v5-prize-pool"
for source in row["source_files"]:
    assert sha(ROOT / source["path"]) == source["sha256"]
case = ROOT / row["directory"]
shutil.copytree(case, RUN / "before" / row["directory"])
for name in ["manifest.json", "ac_categories.json"]:
    destination = RUN / "before/datasets" / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "datasets" / name, destination)
frozen = ["misc/fixed-review/2026-10-29", "misc/fixed-withdrawal/2026-10-30-three-unconfirmed", "misc/fixed-context-supplement/2026-10-30-seven-cases", "misc/fixed-scope-review/2026-10-30-user-scope-and-traces", "misc/fixed-local-patch/2026-10-30-yaxis-setcap"]
baseline = {"case_id": CID, "manifest_sha256": sha(ROOT / "datasets/manifest.json"), "manifest_registry_version": manifest["registry_version"], "datasets": inventory(ROOT / "datasets"), "frozen_runs": {folder: inventory(ROOT / folder) for folder in frozen}}
(RUN / "baseline.json").write_text(json.dumps(baseline, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"case_id": CID, "manifest_registry_version": manifest["registry_version"], "buggy_hashes_verified": True, "frozen_runs": len(frozen)}))
