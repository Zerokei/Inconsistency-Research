"""Compare the A2 address-relation stage across input scopes, before any model."""
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from inputs import ROOT, export, installed_compiler, read
from historical import PROJECTS
from scanner.source import digest, load_audit_scope, read_project


def measure(root, config, scope=None):
    _, files, settings, _ = read_project(root, config, load_audit_scope(scope) if scope else None)
    script = """
const fs=require('fs'), {files, settings, compiler}=JSON.parse(fs.readFileSync(0,'utf8'));
const solc=require(compiler);
const p=require('./scanner/rules/116-source-ast.cjs').pairViews(files,[solc],settings,'0.8.19');
const analysis=require('./scanner/rules/243-build.cjs').analyze(files);
const rows=analysis.rows.filter(x=>x.candidate.receiver==='RngRelayAuction');
console.log(JSON.stringify({production:files.filter(f=>f.role==='production').length,
  rows:rows.map(({candidate:c,stage})=>({receiver:c.receiver,signature:c.signature,stage,
    callers:c.edges.map(e=>[e.caller,e.signature]),file:c.entry.path,line:c.entry.startLine})),
  relayers:p.views.flatMap(v=>v.tree.nodes.filter(c=>c.nodeType==='ContractDefinition' && c.baseContracts
    .some(b=>(b.baseName.name || b.baseName.namePath)==='RngAuctionRelayer')).map(c=>c.name)).sort()}));
"""
    out = subprocess.check_output(["node","-e",script],cwd=ROOT / "Scanner", text=True,
        input=json.dumps(dict(files=files,settings=settings,compiler=str(installed_compiler("0.8.19")))))
    return json.loads(out)


def compare():
    with TemporaryDirectory() as tmp:
        w = Path(tmp)
        export(PROJECTS / "pooltogether-august", w / "full")
        base = w / "full"
        cases = {"original_scope":measure(base / "project",base / "build.json",base / "scope.txt")}
        subset = w / "subset.txt"
        subset.write_text("".join(p for p in (base/"scope.txt").read_text().splitlines(keepends=True)
                                  if not p.rstrip().endswith("/RngAuctionRelayerRemoteOwner.sol")))
        cases["ablation_without_remote_relayer"] = measure(base/"project",base/"build.json",subset)
        source = read(PROJECTS.parent / "test_cases/pooltogether-draw-h2/project.json")
        local = w / "component"
        for name, sha in source["sources"].items():
            p=local/name
            p.parent.mkdir(parents=True,exist_ok=True)
            data=gzip.decompress((PROJECTS.parent/"objects"/sha[:2]/(sha+".gz")).read_bytes())
            if digest(data)!=sha: raise ValueError(name)
            p.write_bytes(data)
        config=w/"component.json"
        config.write_text(json.dumps(source["config"]))
        cases["registered_component"]=measure(local,config)
        return cases


if __name__=="__main__":
    with Path(sys.argv[1]).open("x") as stream:
        json.dump(compare(),stream,ensure_ascii=False,indent=2)
        stream.write("\n")
