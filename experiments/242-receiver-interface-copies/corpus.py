"""Compare the static pipeline for each frozen project in an isolated Node process."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "119-source-authorization-workload"
inventory = json.loads((BASE / "inventory.json").read_bytes())
historical = {r["project_id"]: r for r in json.loads((BASE / "results.json").read_bytes())["bundles"]}

def measure(project):
    key = project["project_id"]
    data = json.loads(subprocess.check_output(["node", HERE / "compare.cjs", key]))
    result = {"project": key}
    identities = {}
    for version in ("before", "after"):
        rows = data[version]
        raw = {tuple(r["id"]) for r in rows}
        edges = {(tuple(r["id"]),tuple(e)) for r in rows for e in r["edges"]}
        primary = {tuple(r["id"]) for r in rows if r["stage"] == "review"}
        assert len(rows) == len(raw)
        identities[version] = {"raw":raw, "edges":edges, "primary":primary}
        result[version] = {k:len(v) for k,v in identities[version].items()}
    assert result["before"]["raw"] == historical[key]["raw"], key
    for label, left, right in (("added","after","before"),("removed","before","after")):
        result[label] = {k:sorted(v - identities[right][k]) for k,v in identities[left].items()}
    return result

if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=3) as pool:
        projects = list(pool.map(measure, inventory["projects"]))
    totals = {}
    for metric in ("before","after","added","removed"):
        totals[metric] = {k:sum(p[metric][k] if metric in ("before","after") else len(p[metric][k])
                              for p in projects) for k in ("raw","edges","primary")}
    assert totals["before"]["primary"] == 87
    report = {"registry_version": inventory["registry_version"], "source_inventory_sha256":
              hashlib.sha256((BASE / "inventory.json").read_bytes()).hexdigest(), "totals":totals, "projects":projects}
    output = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode()
    if sys.argv[1:] == ["--verify"]:
        assert output == (HERE/"corpus.json").read_bytes()
    else:
        assert not sys.argv[1:]
        with (HERE/"corpus.json").open("xb") as f:
            f.write(output)
    print(json.dumps(totals))
