"""Materialize hash-locked project sources, invoke the normal Scanner CLI and retain local reports."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

EX = Path(__file__).resolve().parents[1]
ROOT = EX.parent
BUILD = EX/"313-role-graph-project-solve"
PANEL = EX/"317-credit-decider-panel"


def materialize(job, work, cache):
    builds = json.loads(gzip.decompress((BUILD/"inputs.json.gz").read_bytes()))
    extra = json.loads((EX/"311-production-role-graphs/inputs.json").read_text())["anyswap_token"]
    if job in builds:
        profile = builds[job]["profiles"][0]
        binary = ROOT/profile["compiler"]["path"]
        compiler_hash = profile["compiler"]["sha256"]
    elif job == "signed-control":
        profile = dict(extra,sections={})
        binary = ROOT/extra["binary"]
        compiler_hash = extra["binary_sha256"]
    else:
        raise KeyError(job)
    assert hashlib.sha256(binary.read_bytes()).hexdigest() == compiler_hash
    root = work/"source"
    config = {"production":[],"dependencies":[],"compiler_settings":{k:v for k,v in profile["settings"].items() if k!="remappings"},"remappings":profile["settings"].get("remappings",[]),
              "dependency_only_sections":profile["sections"]}
    for u in profile["sources"]:
        h = u["sha256"]
        raw = ((ROOT/u["source_path"]).read_bytes() if u.get("source_path") else
               gzip.decompress((EX/"303-scanner-037-full-rescan/sources"/h[:2]/(h+".gz")).read_bytes()))
        assert hashlib.sha256(raw).hexdigest() == h
        dest = root / u["path"]
        assert dest.resolve().is_relative_to(root.resolve())
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(raw)
        config["production" if u["role"]=="production" else "dependencies"].append(u["path"])
    (work/"config.json").write_text(json.dumps(config))
    package = binary.parent
    if not (package/"index.js").is_file():
        # soljson-only archives need the same locked wrapper as the build.
        package = work/"compiler.cjs"
        wrapper = ROOT/"Scanner/node_modules/solc/wrapper"
        package.write_text("module.exports=require("+json.dumps(str(wrapper))+")(require("+json.dumps(str(binary))+"));")
    return root,package


def registered_state(work, root):
    provenance = EX/"98-babyswap-mining-evidence/provenance"
    record = json.loads((provenance/"binding.json").read_bytes())
    verified = json.loads(gzip.decompress((provenance/"sourcify.json.gz").read_bytes()))
    runtime = gzip.decompress((provenance/"runtime.bin.gz").read_bytes())
    assert hashlib.sha256(runtime).hexdigest()==record["runtime_sha256"]
    assert bytes.fromhex(verified["runtimeBytecode"]["onchainBytecode"][2:])==runtime
    assert bytes.fromhex(verified["runtimeBytecode"]["recompiledBytecode"][2:])==runtime
    assert int(record["storage_response"],16)==int(record["consumer"],16)
    source="contracts/farm/SwapMining.sol"
    assert (root/source).read_bytes()==verified["sources"][source]["content"].encode()
    assert verified["address"].lower()==record["consumer"] and int(verified["chainId"])==record["network"]
    evidence={k:record[k] for k in ("network","historical_block","router","consumer","storage_slot","storage_response","runtime_sha256")}
    raw=json.dumps(evidence).encode()
    (root/"instance-evidence.json").write_bytes(raw)
    router="contracts/router/BabySmartRouter.sol"
    spec=dict(schema="scanner-instance-state/v1",scenario="frozen-deployment",phase="block-end",
              sources={s:hashlib.sha256((root/s).read_bytes()).hexdigest() for s in
                       (router,source,"contracts/router/BabyBaseRouter.sol")},
              instances={"router":dict(contract="BabySmartRouter",source=router,address=record["router"]),
                         "observer":dict(contract="SwapMining",source=source,address=record["consumer"])},
              evidence={"registry":dict(kind="deployment_record",path="instance-evidence.json",sha256=hashlib.sha256(raw).hexdigest())},
              facts=[dict(instance="router",member="swapMining",kind="storage",target="observer",evidence="registry")])
    loc=work/"state.json"
    loc.write_text(json.dumps(spec))
    return loc


def scan(job, dest, with_state=False):
    from scanner.review import import_receipt
    dest = dest.resolve()
    with TemporaryDirectory() as temp:
        work=Path(temp)
        root,compiler=materialize(job,work,work/"cache")
        for key,body in json.loads((PANEL/"requests.json").read_text()).items():
            raw=(json.dumps(body,ensure_ascii=False,indent=2)+"\n").encode()
            record=json.loads((PANEL/"receipts"/(key+".json")).read_bytes())
            import_receipt(work/"cache",raw,record)
        extra = ["--instance-state",str(registered_state(work,root))] if with_state else []
        proc=subprocess.run([sys.executable,"-m","scanner","scan",str(root),"--config",str(work/"config.json"),
                             "--solc-js",str(compiler),"--detectors","C1,C2,E1,E2,E3","--cache",str(work/"cache"),
                             "--output",str(dest),*extra],cwd=ROOT/"Scanner")
        if proc.returncode not in (0,2) or not (dest/"authorization-graphs.json").is_file():
            raise RuntimeError(f"Scanner failed for {job}")


if __name__=="__main__":
    sys.path.insert(0,str(ROOT/"Scanner"))
    p=argparse.ArgumentParser()
    p.add_argument("job")
    p.add_argument("output",type=Path)
    p.add_argument("--with-state",action="store_true")
    args=p.parse_args()
    scan(args.job,args.output,args.with_state)
