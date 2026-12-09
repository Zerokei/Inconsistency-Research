"""Freeze and replay the existing external-forwarding audit cohort."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / "86-full-detector-e2e"
OBS = HERE.parent / "100-carrot-blinded-evidence/observation-replay"
BOUND = HERE.parent / "105-bound-implementation-task-builder"
sys.path.insert(0, str(HERE.parent / "_shared"))
from src.detection.task_builder import build_fixture_task, select_audit_fixture


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()


def artifacts(registry):
    reg = json.loads(registry)
    assert reg["registry_version"] == 217
    cases = {c["directory"]: c for c in reg["cases"]}
    base = read(BASE / "manifest.json")
    originals = (BASE / "inputs.json").read_bytes()
    prompt = (BASE / "prompt.txt").read_bytes()
    assert sha(originals) == base["tasks_sha256"] and sha(prompt) == base["prompt_sha256"]
    original_tasks = json.loads(originals)
    rows = {k:r for k,r in read(BASE / "inventory.json").items() if r["family"] == "forward"}
    # An archived, already validated neutral observation packet is scoped to its original entry.
    obs_meta = read(OBS / "manifest.json")
    obs_bytes = (OBS / "inputs.json").read_bytes()
    assert sha(obs_bytes) == obs_meta["tasks_sha256"] and sha(prompt) == obs_meta["prompt_sha256"]
    obs = json.loads(obs_bytes)
    sources = {}
    fixture_hashes = {}
    inputs = {}
    assembly = {}
    for key, row in sorted(rows.items()):
        task = original_tasks[key]
        for h in dict.fromkeys([row["source"], *(s for s, _ in row["refs"])]):
            rel = base["source_hashes"][h]
            case = cases[rel.split("/buggy/")[0]]
            s, = [s for s in case["source_files"] if s["path"] == rel]
            assert s["sha256"] == h == sha((ROOT / rel).read_bytes())
            sources[rel] = {k:s.get(k) for k in ("sha256","target_scope")}
        rel = base["source_hashes"][row["source"]]
        case = cases[rel.split("/buggy/")[0]]
        assert case["directory"].startswith("datasets/test_cases/")
        fixture = select_audit_fixture(case, ROOT)
        record = {"mode": "original"}
        built = task
        if fixture:
            fixture_hashes[str(fixture.relative_to(ROOT))] = sha(fixture.read_bytes())
            built, resolution = build_fixture_task(task, case=case, root=ROOT, fixture=read(fixture))
            record["lookup_resolution"] = resolution
            if resolution["status"] == "resolved":
                record["mode"] = "synthetic_binding_and_resolved_source"
        if key in obs:
            assert case["case_id"] == obs_meta["case"] and built == task
            for path, h in obs_meta["source_files"].items():
                assert sha((ROOT / path).read_bytes()) == h
                source, = [s for s in case["source_files"] if s["path"] == path and s["sha256"] == h]
                sources[path] = {k:source.get(k) for k in ("sha256","target_scope")}
            asset = obs_meta["execution_observation_asset"]
            assert asset in case["assets"] and sha((ROOT/asset["path"]).read_bytes()) == asset["sha256"]
            record.update(mode="archived_execution_observation", archive_sha256=sha(obs_bytes), observation=asset)
            built = obs[key]
        assert (built["question"], built["observations"]) == (task["question"], task["observations"])
        inputs[key] = built
        assembly[key] = dict(project=row["project"], name=row["name"], entry_line=row["line"], **record)
    # Verifies the current builder handed off the same neutral packet as the last single-case run.
    for k,t in read(BOUND / "inputs.json").items():
        assert inputs[k] == t
    assert len(inputs) == 30 and Counter(r["mode"] for r in assembly.values()) == {
        "original":28, "synthetic_binding_and_resolved_source":1, "archived_execution_observation":1}
    raw = encode(inputs)
    targets = read(BASE / "reference.json")["forward"]
    assert set(targets) == {"18","23","36","81","101","173"} and all(set(keys) <= inputs.keys() for keys in targets.values())
    config = dict(experiment=108, registry_version=217, registry_sha256=sha(registry), registry_snapshot="registry-217.json.gz",
                  question="Measure strict mechanism recall on the entire frozen forwarding cohort with current available evidence.",
                  selection="All 30 archived forward entries from experiment 86. All receive new independent model turns.",
                  model=base["model"], effort=base["effort"], max_output_tokens=16000, max_turns=30, workers=6,
                  retries="No semantic retry. One byte-identical retry only for confirmed pre-turn transport failure.",
                  evaluation_only={"direct_mechanisms":[18,23,36,101,173], "conditional_mechanism":81, "reference_entries":targets,
                    "scoring":"Require confirmed on the frozen entry, same principal, delegated authority and protected effect. Incomplete/unresolved count as misses. Conditional deployment separately. Classify unmatched alarms against frozen scope only."},
                  baseline_tasks_sha256=sha(originals), prompt_sha256=sha(prompt), tasks_sha256=sha(raw),
                  assembly_sha256=sha(encode(assembly)), source_files=sources, fixture_files=fixture_hashes)
    return {"manifest.json":encode(config),"assembly.json":encode(assembly),"inputs.json":raw,"prompt.txt":prompt}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare","verify","run"])
    parser.add_argument("--retry-before-turn", action="store_true")
    args = parser.parse_args()
    snapshot = HERE / "registry-217.json.gz"
    if args.action == "prepare" and not snapshot.exists():
        raw = (ROOT / "datasets/manifest.json").read_bytes()
        assert sha(raw) == "c5b3fbf1a002dc2eeceacf3ec416f5bfbbfe3bbce5fdd3c3337ca82dfc9e6ac3"
        with snapshot.open("xb") as out:
            out.write(gzip.compress(raw, mtime=0))
    for filename,data in artifacts(gzip.decompress(snapshot.read_bytes())).items():
        dest = HERE / filename
        if args.action == "prepare" and not dest.exists():
            with dest.open("xb") as f:
                f.write(data)
        saved = dest.read_bytes()
        if filename == "manifest.json":
            # Retain the original manifest bytes. An unordered path inventory in
            # preflight affected JSON key order only, never the model request.
            if saved != data and (sha(saved) != "7e208db8c1b7800183ba297b3b5bb7ada573fdacf402b45769b7b70424cce7a9"
                                  or json.loads(saved) != json.loads(data)):
                raise ValueError("Frozen manifest differs")
        elif saved != data:
            raise ValueError(f"Frozen file differs: {filename}")
    if args.action == "run":
        sys.path.insert(0, str(HERE.parent / "82-external-identity-taint"))
        import run
        os.environ["OPENAI_API_KEY"] = run.api_key()
        run.HERE = HERE
        sys.argv[1:] = ["--workers","6"] + (["--retry-before-turn"] if args.retry_before_turn else [])
        run.main()


if __name__ == "__main__":
    main()
