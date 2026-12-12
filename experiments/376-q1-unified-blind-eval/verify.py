"""Coordinator-side integrity and dispatch checks. Run from any directory."""
import gzip
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path


EXPERIMENT = Path(__file__).resolve().parent
ROOT = EXPERIMENT.parents[1]
SEAL = ROOT / ".agents/skills/q1-blind-formalize/scripts/seal_bundle.py"


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def original_bytes(source):
    filename, _, fragment = source["source"].partition("#")
    path = ROOT / filename
    if not fragment:
        return path.read_bytes()
    if fragment == "gzip":
        return gzip.decompress(path.read_bytes())
    if path.name.endswith(".json.gz"):
        return json.loads(gzip.decompress(path.read_bytes()))[fragment].encode()
    text = path.read_text()
    block = re.search(r"^BEGIN SOURCE " + re.escape(fragment)
                      + r"\n(.*?)^END SOURCE " + re.escape(fragment) + r"$", text, re.M | re.S)
    lines = [line.split(" | ", 1)[1] for line in block[1].splitlines()]
    for newline in ("\n", "\r\n"):
        for end in ("", newline):
            data = (newline.join(lines) + end).encode()
            if digest(data) == source["sha256"]:
                return data
    raise ValueError(f"Unmatched snapshot fingerprint: {path}#{fragment}")


def inspect_packages(manifest):
    inputs = EXPERIMENT / "inputs"
    plan = read(EXPERIMENT / "dispatch_plan.json")
    r2 = manifest["r2_recheck"]
    ids = [f"u{i:02d}" for i in range(1, 45)]
    assert {path.name for path in inputs.iterdir()} == {*ids, "neutral_brief.md", "neutral_brief_r2.md"}
    assert digest((EXPERIMENT / r2["brief"]).read_bytes()) == r2["brief_sha256"]
    assert digest((ROOT / r2["template"]).read_bytes()) == r2["template_sha256"]
    assert r2["parent_brief_sha256"] == manifest["input_brief_sha256"]
    assert [job["package"] for job in plan["jobs"]] == ids
    assert [pkg["package"] for pkg in manifest["packages"]] == ids
    assert sorted(sum(plan["batches"], []) + plan["held"]) == ids
    assert len({p["benchmark_id"] for p in manifest["packages"]}) == len(ids)
    for path, sha in manifest["tools"].items():
        archived = EXPERIMENT / r2["parent_template_archive"] if path == r2["template"] else ROOT / path
        assert digest(archived.read_bytes()) == sha, path
    cohort = manifest["cohort"]
    assert digest((ROOT / cohort["cohort"]).read_bytes()) == cohort["cohort_sha256"]
    assert digest((ROOT / "datasets/manifest.json").read_bytes()) == manifest["dataset_manifest_sha256"]
    brief = (inputs / "neutral_brief.md").read_bytes()
    assert digest(brief) == manifest["input_brief_sha256"]
    receipts = {}
    with tempfile.TemporaryDirectory(dir=EXPERIMENT) as tmp:
        terms = Path(tmp) / "terms.txt"
        for package, job in zip(manifest["packages"], plan["jobs"], strict=True):
            key = package["package"]
            folder = inputs / key
            scenario = read(folder / "scenario.json")
            assert job["input"] == f"inputs/{key}" and job["output"] == f"models/{key}_paths.json"
            assert job["entry"] == scenario["entry"]["source_ref"] and job["scope"] == scenario["scope"]
            assert job["isolated_validation"] in (folder / "dispatch.txt").read_text()
            assert (folder / "brief.md").read_bytes() == brief
            assert (folder / "validate_model.py").read_bytes() == (SEAL.parent / "validate_model.py").read_bytes()
            filename, line = job["entry"].rsplit(":", 1)
            assert re.search(r"\bfunction\s+\w+", (folder / filename).read_text().splitlines()[int(line) - 1])
            assert scenario["entry"]["instance"] in read(folder / "state.json")["instances"]
            assert read(folder / "build.json")["groups"] == package["build"]
            paths = {s["path"] for s in package["sources"]}
            assert paths == {str(p.relative_to(folder)) for p in folder.rglob("*.sol")}
            assert paths == set().union(*(g["units"].keys() for g in package["build"].values()))
            for source in package["sources"]:
                data = (folder / source["path"]).read_bytes()
                assert digest(data) == source["sha256"] and data == original_bytes(source), source["path"]
            terms.write_text("\n".join(manifest["private_scan_terms"] + package["private_scan_terms"]) + "\n")
            result = subprocess.run([sys.executable, "-B", str(SEAL), str(folder), str(terms)],
                                    capture_output=True, text=True)
            if result.returncode:
                raise ValueError(f"{key}: {result.stderr.strip()}")
            receipts[key] = json.loads(result.stdout)
    return receipts


if __name__ == "__main__":
    data = read(EXPERIMENT / "manifest.json")
    assert digest((EXPERIMENT / "dispatch_plan.json").read_bytes()) == data["dispatch_plan_sha256"]
    receipts = inspect_packages(data)
    assert all(receipts[p["package"]] == p["seal"] for p in data["packages"])
    r2 = data["r2_recheck"]
    assert set(r2["packages"]) == set(r2["input_seals"]) == {"u01", "u23", "u24"}
    for key in r2["packages"]:
        files = [[name, r2["brief_sha256"] if name == "brief.md" else sha]
                 for name, sha in receipts[key]["files"]]
        assert digest(json.dumps(files, ensure_ascii=False, separators=(",", ":")).encode()) == r2["input_seals"][key]
    print(f"{len(receipts)} bundle seals reproduced; source bytes, job routing and fingerprints match.")
