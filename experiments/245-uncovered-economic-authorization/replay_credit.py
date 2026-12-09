"""Replay the released E3 selector on the selected production units without Taint."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def context_check(selector, inputs, entry):
    run = subprocess.run(["node", selector], cwd=ROOT,
                         input=json.dumps({"units": [inputs], "contexts": True}),
                         text=True, capture_output=True)
    if run.returncode:
        return {"state": "failed", "returncode": run.returncode,
                "errors": [s.strip() for s in run.stderr.splitlines() if "Error:" in s]}
    result, = json.loads(run.stdout)
    candidate, = (c for c in result["candidates"]
                  if [c["host"], c["signature"].split("(")[0]] == entry)
    refs = [result["fragments"][key] for key in dict.fromkeys(candidate["docs"])]
    return {"state": "assembled_fragments", "entry": candidate["signature"],
            "characters": sum(len(f["code"]) for f in refs),
            "local_fragments": [[f["unit"], f["line"], f["signature"]] for f in refs]}


def replay():
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    spec = manifest["static_replay"]
    registry = gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes())
    assert digest(registry) == manifest["registry_sha256"]
    catalog = (ROOT / spec["unit_catalog"]).read_bytes()
    assert digest(catalog) == spec["unit_catalog_sha256"]
    release = (ROOT / manifest["baseline"]).read_bytes()
    assert digest(release) == manifest["baseline_sha256"]
    selector = ROOT / spec["selector"]
    assert digest(selector.read_bytes()) == json.loads(release)["components"][
        selector.relative_to(ROOT / "experiments").as_posix()
    ]
    wanted = {
        f["case"]: s["id"] for s in manifest["samples"] if s["id"] in spec["ids"]
        for f in s["findings"]
    }
    results = []
    for unit in json.loads(catalog):
        ids = sorted({wanted[Path(p).parts[2]] for p in unit["aliases"]
                      if Path(p).parts[2] in wanted})
        if not ids or not unit["production"]:
            continue
        path = unit["path"]
        assert digest((ROOT / path).read_bytes()) == unit["sha"] == manifest["source_sha256"][path]
        inputs = {k: unit[k] for k in ("project", "path", "sha", "version", "production", "target_scope")}
        run = subprocess.run(["node", selector], cwd=ROOT,
                             input=json.dumps({"units": [inputs], "contexts": False}),
                             text=True, capture_output=True, check=True)
        result, = json.loads(run.stdout)
        assert result["state"] == unit["state"] and result["entries"] == unit["public_entries"]
        assert len(result["candidates"]) == unit["candidates"]
        row = {"ids": ids, "path": path, **result}
        for i in ids:
            if i in spec["check_contexts"]:
                row["context_check"] = context_check(selector, inputs, spec["check_contexts"][i])
        results.append(row)
    assert {i for r in results for i in r["ids"]} == set(spec["ids"])
    return results


if __name__ == "__main__":
    print(json.dumps(replay(), ensure_ascii=False, indent=2))
