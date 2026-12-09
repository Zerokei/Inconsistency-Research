"""Repair only the v3 partial package root inventory; never invoke inference."""
from pathlib import Path
import copy
import hashlib
import json
import shutil

BASE = Path(__file__).resolve().parent.parent
SOURCE = BASE / "results/judge-cost-pilot-v5-finalization/pool-partial-recovery-v3"
OUTPUT = SOURCE.with_name("pool-partial-recovery-v4")
EXPECTED = "2d11c6c871e330665175c3c5c8e3a8b4f3bf271faaec43bd31794c7be06859c4"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                   separators=(",", ":")).encode()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def derive():
    if OUTPUT.exists() or sha(SOURCE / "recovery-manifest.json") != EXPECTED:
        raise ValueError("Source differs or replacement already exists")
    manifest = json.loads((SOURCE / "recovery-manifest.json").read_text())
    if manifest["status"] != "partial_replay_ready" or manifest["case_is_complete"] is not False:
        raise ValueError("Only the exact incomplete package can be derived")
    for ref in manifest["artifacts"].values():
        rel = Path(ref["path"])
        if rel.is_absolute() or ".." in rel.parts or sha(SOURCE / rel) != ref["sha256"]:
            raise ValueError("Source artifact mismatch")
    effective = json.loads((SOURCE / "effective-stage-map.json").read_text())
    before = copy.deepcopy(effective)
    root = effective["roots"]["pool_offline_recovery"]
    response_ref = manifest["artifacts"]["responses_snapshot"]
    if len(root["identity_files"]) != 3 or canonical(root["identity_files"] + [response_ref]) != root["identity_sha256"]:
        raise ValueError("The known three-versus-four identity mismatch is absent")
    root["identity_files"].append(response_ref)
    root["path"] = str(OUTPUT)
    if effective["effective_cases"] != before["effective_cases"]:
        raise ValueError("Case judgments changed")
    shutil.copytree(SOURCE, OUTPUT)
    write(OUTPUT / "effective-stage-map.json", effective)
    ref = manifest["artifacts"]["effective_stage_map"]
    ref["sha256"] = manifest["effective_stage_map_sha256"] = sha(OUTPUT / ref["path"])
    ref["bytes"] = (OUTPUT / ref["path"]).stat().st_size
    manifest["derivation"] = {"source_manifest_sha256": EXPECTED,
        "source_path": str(SOURCE), "change": "Add the already-hashed response snapshot to root identity_files",
        "case_judgments_changed": False, "model_calls": 0}
    write(OUTPUT / "recovery-manifest.json", manifest)
    return {"output": str(OUTPUT), "status": manifest["status"],
            "manifest_sha256": sha(OUTPUT / "recovery-manifest.json"), "model_calls": 0}


if __name__ == "__main__":
    print(json.dumps(derive()))
