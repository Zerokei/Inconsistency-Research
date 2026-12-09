"""Freeze the development cohort and materialize a label-free source bundle."""
import gzip
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PARENT = ROOT / "experiments/153-pair-level3-census"
SNAPSHOT = ROOT / "experiments/148-receiver-origin-authority/registry-236.json.gz"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(path, obj):
    with path.open("x") as out:
        json.dump(obj, out, indent=2, ensure_ascii=False)
        out.write("\n")


def prepare(destination):
    raw = gzip.decompress(SNAPSHOT.read_bytes())
    assert sha(raw) == json.loads((PARENT / "manifest.json").read_text())["registry_sha256_uncompressed"]
    directory = {c["case_id"]: c for c in json.loads(raw)["cases"] if c["status"] == "classified"}
    changed = {c["id"] for c in json.loads((PARENT / "scope-correction.json").read_text())["corrections"]}
    cohort = {}
    for name in ("early", "remaining"):
        for row in json.loads((PARENT / (name + ".json")).read_text()):
            if row["verdict"] == "pass" and row["id"] not in changed:
                cohort[row["anchors"][0].split("/")[2]] = row["id"]
    assert len(cohort) == 16
    destination.mkdir(parents=True, exist_ok=False)
    inventory = []
    for i, case in enumerate(sorted(cohort), 1):
        sample = f"S{i:02d}"
        folder = destination / sample
        folder.mkdir()
        files, origins = [], []
        for j, f in enumerate(directory[case]["source_files"], 1):
            source = ROOT / f["path"]
            data = source.read_bytes()
            assert sha(data) == f["sha256"]
            unit = f["path"].split("/buggy/")[1]
            assert not {"test", "tests", "mock", "mocks", "poc"} & set(Path(unit).parts)
            key = f"u{j:03d}"
            (folder / key).write_bytes(data)
            scope = f.get("target_scope")
            if scope:
                assert scope["source_sha256"] == sha(data)
                for s in scope["dependency_only_sections"]:
                    assert sha(b"".join(data.splitlines(keepends=True)[s["start_line"]-1:s["end_line"]])) == s["sha256"]
            files.append(dict(path=key, unit=unit, sha256=f["sha256"], target_scope=scope))
            origins.append(dict(neutral=key, path=f["path"], sha256=f["sha256"], target_scope=scope))
        save(folder / "units.json", files)
        inventory.append(dict(sample=sample, mechanism=cohort[case], case=case, sources=origins))
    manifest = dict(experiment=176, registry_version=236, registry_snapshot=str(SNAPSHOT.relative_to(ROOT)),
                    registry_sha256=sha(raw), protocol_sha256=sha((HERE/"protocol.md").read_bytes()),
                    model=None, prompt=None, budget="K=1,2 per concrete leaf contract; no model calls",
                    selection="All 16 adjudicated 153 mechanisms; primary case snapshot per decision",
                    upstream={p.name:sha(p.read_bytes()) for p in (PARENT/"manifest.json",PARENT/"scope-correction.json",PARENT/"early.json",PARENT/"remaining.json")},
                    samples=inventory)
    if (HERE / "manifest.json").exists():
        assert json.loads((HERE / "manifest.json").read_text()) == manifest
    else:
        save(HERE / "manifest.json", manifest)


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
