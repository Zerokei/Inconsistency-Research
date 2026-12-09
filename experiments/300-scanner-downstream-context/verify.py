"""Rebuild the two evidence packages from the archived audit sources without inference."""
import argparse
from hashlib import sha256
import gzip
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCANNER = ROOT / "Scanner"
sys.path.insert(0, str(ROOT/"misc/dataset-workbench"))
sys.path.insert(0, str(SCANNER))
from foundry_project import export, export_instance_state
from project_inputs import installed_compiler
from scanner.review import review


def read(path):
    return json.loads(path.read_bytes())


def scan_project(row, folder):
    bundle = ROOT/row["project"]
    state = ROOT/row["state"]
    stage = folder/"inputs"
    if row["scope"] == "scope.txt":
        export(bundle, stage, instance_state=state)
        compiler = installed_compiler(row["compiler"])
    else:
        meta = read(bundle/"provenance.json")
        sources = json.loads(gzip.decompress((bundle/"sources.json.gz").read_bytes()))
        assert sources.keys() == meta["sources"].keys()
        for name, text in sources.items():
            assert sha256(text.encode()).hexdigest() == meta["sources"][name]["sha256"]
            path = stage/"project"/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode())
        export_instance_state(state, stage, meta["sources"])
        compiler = ROOT/"experiments/17-generic-expansion-validation/environment/solcjs-exact"/row["compiler"]
    common = [stage/"project","--config",bundle/"build.json","--audit-scope",bundle/row["scope"],"--solc-js",compiler]
    # Read back the exact deployment conditions with the same compiler before scanning.
    query = folder/"queries.json"
    query.write_text(json.dumps([{k:v for k,v in fact.items() if k not in ("target","evidence")}
                                 for fact in read(state)["facts"]]))
    command = [sys.executable, "-m", "scanner"]
    output = subprocess.check_output([*command, "state", *common,"--instance-state",stage/"instance-state.json",
                                      "--queries",query],cwd=SCANNER)
    assert [r["target"] for r in json.loads(output)["reads"]] == [f["target"] for f in read(state)["facts"]]
    results = {}
    for mode in ("source_only","with_state"):
        out = folder/mode
        args = [*command,"scan",*common,"--detectors",row["detector"],"--static-only","--output",out]
        if mode=="with_state":
            args += ["--instance-state",stage/"instance-state.json"]
        proc = subprocess.run(args,cwd=SCANNER,capture_output=True,text=True)
        if proc.returncode not in {0,2} or not (out/"report.json").is_file():
            raise RuntimeError(proc.stderr)
        report=read(out/"report.json")
        detector=report["detectors"][row["detector"]]
        item, = [i for i in detector["items"] if i["contract"]==row["contract"] and i["entry"].split("(")[0]==row["entry"]]
        status,stages,_ = review(row["detector"],item,None,False)
        sites=item["downstream"]["sites"]
        assert report["version"]=="0.3.7" and report["compiler"].startswith(row["compiler"]+"+")
        mapped={r["file"]:r for r in item["document_line_map"]}
        def excerpt(path, token):
            for doc in item["task"]["documents"]:
                source=mapped[doc["file"]]
                if source["path"].endswith("/"+path):
                    for text in doc["lines"]:
                        shown,code=text.split(" ",1)
                        if token in code:
                            return dict(path=source["path"],line=int(shown)-source["first_line"]+1,code=code)
            return None
        evidence={}
        if row["detector"]=="A1":
            evidence["concrete_member_ledger"]=excerpt("Pools.sol","mapTokenMember_Units[token][member] -= units")
            if mode=="with_state":
                assert any("mapTokenMember_Units[token][member] -=" in line for d in item["decision"]["downstream_documents"] for line in d["lines"])
        else:
            evidence["inherited_transferFrom"]=excerpt("ERC20.sol","function transferFrom(")
            evidence["allowance_read"]=excerpt("ERC20.sol","_allowance[src][msg.sender]")
            if mode=="with_state":
                assert all(r["when"]["scope"]=="only_for_registered_arguments" and
                           r["when"]["arguments"]==read(state)["facts"][1]["arguments"]
                           for site in sites for r in site["outcomes"])
        assert all(bool(v)==(mode=="with_state") for v in evidence.values()), (row["contract"],evidence)
        assert item["downstream"]["complete"]==(mode=="with_state"), (row["contract"],sites)
        assert item["status"]==("static_candidate" if mode=="with_state" else "incomplete_task_context")
        assert stages[0]["stage"]==({"A1":"decider","C1":"taint"}[row["detector"]] if mode=="with_state" else "evidence")
        results[mode] = dict(compiler=report["compiler"],implementation_sha256=report["implementation_sha256"],
                             production=sum(s["role"]=="production" for s in report["sources"]),candidates=detector["candidates"],
                             status=item["status"],next_stage=stages[0]["stage"],request_sha256=stages[0].get("request_sha256"),
                             task_id=item["review_task_id"],
                             lines=sum(len(d["lines"]) for d in item["task"]["documents"]),source_checks=evidence,
                             sites=[dict(source=s["source"],line=s["line"],member=s["member"],
                                         outcomes=[{k:v for k,v in r.items() if k in {"status","when","target_code"}} for r in s["outcomes"]]) for s in sites])
    assert results["source_only"]["candidates"]==results["with_state"]["candidates"]
    return results


def opaque_control(control, folder):
    factory = runpy.run_path(str(ROOT/control["input_adapter"]))
    case = control["case_id"]
    factory["sample"](case, control["compiler"], folder)
    out = folder/"scan"
    command = [sys.executable,"-m","scanner","scan",folder/"project","--config",folder/"build.json",
               "--solc-js",folder/"solc.cjs","--instance-state",folder/"state.json","--detectors","C1",
               "--static-only","--output",out]
    scan = subprocess.run(command, cwd=SCANNER, capture_output=True, text=True)
    assert scan.returncode == 2 and (out/"report.json").is_file(), scan.stderr
    item, = [r for r in read(out/"report.json")["detectors"]["C1"]["items"] if r["entry"].split("(")[0]==control["entry"]]
    site, = item["downstream"]["sites"]
    outcome, = site["outcomes"]
    assert outcome["reads"][0]["status"]=="known" and "target_code" not in outcome["reads"][0]
    assert outcome["status"]=="missing_target_code" and item["status"]=="incomplete_task_context"
    assert [s["stage"] for s in item["stages"]]==["evidence"]
    return dict(status=item["status"],phase=outcome["phase"],source=site["source"],line=site["line"],
                binding=outcome["reads"][0]["target"],reason=outcome["status"])


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output",type=Path,help="写入新的验收结果，默认只读比对")
    args=cli.parse_args()
    manifest=read(HERE/"manifest.json")
    for path,expected in manifest["sha256"].items():
        raw=(ROOT/path).read_bytes() if path!="datasets/manifest.json" else gzip.decompress((ROOT/manifest["registry_snapshot"]).read_bytes())
        assert sha256(raw).hexdigest()==expected,path
    records={}
    for row in manifest["projects"]:
        with TemporaryDirectory() as tmp:
            records[row["case_id"]]=scan_project(row,Path(tmp))
        assert all(r["implementation_sha256"]==manifest["scanner_implementation_sha256"]
                   for r in records[row["case_id"]].values())
    with TemporaryDirectory() as tmp:
        records["opaque_control"]=opaque_control(manifest["opaque_control"],Path(tmp))
    if args.output:
        with args.output.open("x") as fp:
            json.dump(records,fp,ensure_ascii=False,indent=2)
            fp.write("\n")
    else:
        assert sha256((HERE/"results.json").read_bytes()).hexdigest()==manifest["results_sha256"]
        assert records==read(HERE/"results.json")
    print("两份原审范围的四次静态扫描，以及 Carrot 目标源码缺失对照，均已核对。")


if __name__=="__main__":
    main()
