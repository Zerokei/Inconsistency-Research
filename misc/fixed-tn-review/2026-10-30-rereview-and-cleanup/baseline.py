"""Preserve the parent dataset before removing fixed-production work records."""
from pathlib import Path
import hashlib
import json
import shutil

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(folder):
    return {str(path.relative_to(ROOT)): {"sha256": sha(path), "bytes": path.stat().st_size} for path in sorted(folder.rglob("*")) if path.is_file()}


assert not (RUN / "baseline.json").exists()
manifest = json.loads((ROOT / "datasets/manifest.json").read_text())
selected = []
for row in manifest["cases"]:
    case = ROOT / row["directory"]
    path = case / "description/assets/fixed-version.json"
    if path.exists() and json.loads(path.read_text()).get("checked_at") == "2026-10-30":
        selected.append(row["case_id"])
        shutil.copytree(case, RUN / "before" / row["directory"])
for name in ["manifest.json", "ac_categories.json"]:
    path = RUN / "before/datasets" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "datasets" / name, path)
frozen = ["misc/fixed-review/2026-10-29", "misc/fixed-withdrawal/2026-10-30-three-unconfirmed", "misc/fixed-context-supplement/2026-10-30-seven-cases", "misc/fixed-scope-review/2026-10-30-user-scope-and-traces", "misc/fixed-local-patch/2026-10-30-yaxis-setcap", "misc/fixed-caller-supplement/2026-10-30-pooltogether-remediation"]
baseline = {"selected_cases": selected, "manifest_registry_version": manifest["registry_version"], "manifest_sha256": sha(ROOT / "datasets/manifest.json"), "datasets": inventory(ROOT / "datasets"), "frozen_runs": {folder: inventory(ROOT / folder) for folder in frozen}}
(RUN / "baseline.json").write_text(json.dumps(baseline, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"registry_version": manifest["registry_version"], "selected_cases": selected, "frozen_runs": len(frozen)}, ensure_ascii=False))
