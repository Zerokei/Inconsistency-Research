"""Run the archived v3 verdict on the complete replacement packet population."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path.insert(0, str(EXP / "103-init-full-replay"))
import replay as v3

PACKETS = HERE / "inputs.json"
CORE = EXP.parent / "misc/planning/initialization-core-scope.json"
BASE = EXP / "103-init-full-replay"
MANIFEST = HERE / "manifest.json"


def freeze():
    old = v3.read(BASE / "manifest.json")
    files = [PACKETS, CORE, BASE / "replay.py", BASE / "alarm-matrix.json",
             v3.FIRST / "prompt.txt", v3.SECOND / "v3/prompt.txt", Path(__file__),
             v3.FIRST / "trial.py", v3.SECOND / "audit.py", v3.SECOND / "reconcile.py",
             EXP / "106-init-task-evidence/manifest.json", v3.OLD / "oracle.json", v3.OLD / "matrix.json",
             v3.OLD / "syntax-fix/entries.json", BASE / "results.json"]
    spec = v3.read(EXP / "106-init-task-evidence/manifest.json")
    reference = EXP / "106-init-task-evidence/inputs.json"
    assert v3.digest(reference) == spec["output_sha256"]
    before, after = v3.read(reference), v3.read(PACKETS)
    assert before.keys() == after.keys() and len(after) == 119
    for k in before:
        after[k]["source_evidence"].pop("configuration_writes")
        assert before[k] == after[k]
    files.extend([reference, HERE/"configuration.cjs", HERE/"build.cjs", HERE/"task-builder.cjs",
                  EXP/"107-init-evidence-full-retest/scores.json",
                  EXP/"107-init-evidence-full-retest/root-review.json"])
    v3.write_once(MANIFEST, dict(experiment=109, registry_version=213,
        registry_sha256=spec["registry_sha256"], dependency_registry_version=217,
        dependency_registry_sha256=spec["dependency_registry_sha256"],
        selection="All 119 version-bound tasks from 116 entries across the frozen 100-project scan. No prior answers reused.",
        question="Does the source evidence builder improve source-level root recovery at the same candidate and prompt scope?",
        scoring="47 core findings and 31 mechanisms; review actual answers by root, deduplicate by case and root. Use registry 218 first-authorization rule for Unlock 131. Compare against 107. Unknown deployment does not establish exposure.",
        budget="119 fresh first stages, at most 119 conditional reviews, eight workers, zero semantic resampling. Only DNS failure prior to transmission eligible for one retry.",
        model=old["model"], effort=old["effort"], max_output_tokens=old["max_output_tokens"],
        artifacts={str(p.relative_to(EXP.parent)):v3.digest(p) for p in files}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["freeze", "run", "verify"])
    opts = parser.parse_args()
    if opts.action == "freeze":
        freeze()
        return
    cfg = v3.read(MANIFEST)
    for name, digest in cfg["artifacts"].items():
        assert v3.digest(EXP.parent / name) == digest, name
    packets = v3.read(PACKETS)
    assert len(packets) == 119
    # The archived transport, prompt serialization and routing policy are shared.
    # Only the packet population and receipt destination change.
    v3.HERE, v3.cfg, v3.offline = HERE, cfg, opts.action == "verify"
    v3.p1 = (v3.FIRST / "prompt.txt").read_text()
    v3.p2 = (v3.SECOND / "v3/prompt.txt").read_text()
    if not v3.offline:
        (HERE / "receipts").mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(v3.review, packets.items()))
    out = HERE / "results.json"
    if out.exists() or v3.offline:
        assert v3.read(out) == rows
    else:
        v3.write_once(out, rows)
    print("Tasks", len(rows), "routed", sum(r["routed"] for r in rows),
          "incomplete", sum(r["final"] == "incomplete" for r in rows))


if __name__ == "__main__":
    main()
