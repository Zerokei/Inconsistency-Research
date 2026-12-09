"""Run the current 117-case project partition and compare both screens on identical candidates."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from subprocess import check_output
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent/"242-receiver-interface-copies"
def read(path):
    return json.loads(path.read_bytes())

if __name__ == "__main__":
    ref=read(BASE/"current.json")
    projects=read(HERE.parent/"119-source-authorization-workload/inventory.json")["projects"]
    def run(project):
        return json.loads(check_output(["node",HERE/"project.cjs",project["project_id"]]))
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows=list(pool.map(run,projects))
    totals={k:sum(r[k] for r in rows) for k in ("before","after","raw")}
    totals.update({k:sum(len(r[k]) for r in rows) for k in ("added","removed","enriched")})
    assert len(rows)==ref["projects"] and totals["raw"]==ref["totals"]["after"]["raw"]
    assert totals["before"]==ref["totals"]["after"]["primary"]
    assert totals["after"]==totals["before"]+totals["added"]-totals["removed"]
    report=dict(registry_version=ref["registry_version"],cases=ref["cases"],projects=len(rows),
                manifest_sha256=ref["manifest_sha256"],totals=totals,rows=rows)
    result=(json.dumps(report,ensure_ascii=False,indent=2)+"\n").encode()
    if sys.argv[1:]==["--verify"]:
        assert result==(HERE/"corpus.json").read_bytes()
    else:
        assert not sys.argv[1:]
        with (HERE/"corpus.json").open("xb") as f:
            f.write(result)
    print(totals)
