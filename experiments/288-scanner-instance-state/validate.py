"""Offline checks of instance identity only. Rebuild inputs in a fresh directory."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCANNER = ROOT / "Scanner"
DATA = ROOT / "datasets/test_cases"
PACKS = ROOT / "datasets/scanner_inputs/r405"
COMPILERS = ROOT / "experiments/282-scanner-source-intake/compiler.cjs"
CARROT = "dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report"
PHOENIX = "dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report"
GYM = "dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report"
CASES = [("vader-h14","0.8.3"),("traitforge-h6","0.8.20"),("traitforge-m8","0.8.20"),
         ("traitforge-m17","0.8.20"),("wildcat-h3","0.8.20"),(CARROT,"0.8.6"),
         (PHOENIX,"0.5.16"),("yield-m7","0.8.25"),(GYM,"0.8.12")]


def read(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()

def materialize(cid, directory):
    pack=read(PACKS/"test_cases"/cid/"project.json")
    for unit, sha in pack["sources"].items():
        content=gzip.decompress((PACKS/"objects"/sha[:2]/(sha+".gz")).read_bytes())
        assert sha256(content).hexdigest()==sha
        dest=directory/unit
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(content)
    return pack["config"]


def sample(cid, version, folder, *, simulated_pool=False):
    source_root = folder/"project"
    source_root.mkdir()
    case = DATA/cid
    assets = case/"description/assets"
    spec = dict(schema="scanner-instance-state/v1", scenario="local_deployment", phase="configured",
                sources={}, instances={}, evidence={}, facts=[])
    queries, expected = [], []
    config = {"production":[], "dependencies":[]}
    def copy(src, dest):
        target = source_root/dest
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,target)
    def instance(alias, unit, contract):
        spec["instances"][alias] = dict(source=unit,contract=contract)
        spec["sources"][unit] = fingerprint(source_root/unit)
    def evidence(key, source, kind, **kwargs):
        path = "evidence/"+source.name
        copy(source,path)
        spec["evidence"][key] = dict(kind=kind,path=path,sha256=fingerprint(source),**kwargs)
    def query(alias,kind,member,target=None,arguments=None):
        q = dict(instance=alias,kind=kind,member=member)
        if arguments is not None:
            q["arguments"] = arguments
        queries.append(q)
        expected.append(target)
        return q
    if cid == GYM:
        unit = "contracts/GymVaultsBank.sol"
        config = materialize(cid,source_root)
        config.pop("contracts")
        config["production"]=[unit]
        instance("bank_code",unit,"GymVaultsBank")
        spec["instances"]["bank_proxy"]={"code":"bank_code","evidence":"deployment"}
        evidence("deployment",assets/"bank-upgrade-receipts.json","deployment_record")
        # Registered upgrade interval establishes the code identity only.
        if simulated_pool:
            spec["scenario"]="hypothetical_pair"
            pool_unit="MainContractFlattened.sol"
            config["dependencies"].append(pool_unit)
            instance("pool",pool_unit,"GymSinglePool")
            basis=folder/"pairing.json"
            save(basis,{"kind":"synthetic_condition","BankProxy.singlePoolAddress":"pool",
                        "scope":"This is a local deployment assumption."})
            evidence("pairing",basis,"local_fixture")
            spec["facts"].append(dict(query("bank_proxy","storage","singlePoolAddress","pool"),
                                      target="pool",evidence="pairing"))
        else:
            query("bank_proxy","storage","singlePoolAddress")
    elif cid == "yield-m7":
        old = assets/"audit-fixtures/pool-address-r1.json"
        fixture = read(old)
        unit = fixture["source_unit"]
        copy(case/unit,unit)
        config["production"]=[unit]
        evidence("fixture",old,"lookup_fixture")
        for alias, node in fixture["instances"].items():
            instance(alias,unit,node["contract"])
            spec["instances"][alias]["address"]=node["address"]
        lookup=fixture["lookup"]
        addresses={v["address"]:k for k,v in fixture["instances"].items()}
        factory=addresses[fixture["instances"]["router"]["immutables"]["factory"]]
        target=addresses[lookup["returns"]]
        query("router","immutable","factory",factory)
        query(addresses[lookup["receiver"]],"getter",lookup["signature"],target,lookup["arguments"])
        query(factory,"getter",lookup["signature"],arguments=list(reversed(lookup["arguments"])))
    else:
        old = assets/"instance-bindings.json"
        graph=read(old)
        if cid=="wildcat-h3":
            # Keep original graph source-unit identities; rebuild the verified dependency closure below buggy/.
            original=materialize(cid,source_root/"buggy")
            config={"production":["buggy/"+p for p in original["production"]],
                    "dependencies":["buggy/"+p for p in original["dependencies"]],
                    "remappings":[s.replace("=", "=buggy/",1) for s in original["remappings"]],
                    "compiler_settings":original["compiler_settings"]}
        for alias, node in graph["instances"].items():
            if "role" in node:
                spec["instances"][alias]={"account":True}
            elif cid==CARROT and alias=="pool":
                spec["instances"][alias]={"opaque":True}
            else:
                unit=node["source_unit"]
                if cid!="wildcat-h3" and unit not in config["production"]+config["dependencies"]:
                    copy(case/unit,unit)
                    config["production" if not config["production"] else "dependencies"].append(unit)
                instance(alias,unit,node["contract"])
        if cid==PHOENIX:
            snap=assets/"storage-snapshots/block-40067322-r1.json"
            value=read(snap)
            evidence("snapshot",snap,"historical_state",**{k:value["at"][k] for k in ("chain_id","block_hash","position")})
            # Source-verified delegated execution context from the case's archived getter forwarding record.
            evidence("forwarding",assets/"getter-trace.json","deployment_record")
            spec["instances"]["pool_code"]=spec["instances"]["pool"]
            spec["instances"]["pool"]={"code":"pool_code","evidence":"forwarding"}
        else:
            evidence("graph",old,"binding_graph")
        for edge in graph["bindings"]:
            kind="immutable" if cid=="wildcat-h3" else "storage"
            q=query(edge["from_instance"],kind,edge["field"]["name"],edge["to_instance"])
            if cid==PHOENIX:
                spec["facts"].append(dict(q,target=edge["to_instance"],evidence="snapshot"))
        if cid==PHOENIX:
            query("pool_code","storage","phxSwapLib")
        if cid==CARROT:
            query("pool","storage","owner")
    save(folder/"state.json",spec)
    save(folder/"queries.json",queries)
    save(folder/"build.json",config)
    wrapper=folder/"solc.cjs"
    wrapper.write_text("module.exports=require("+json.dumps(str(COMPILERS))+").load("+json.dumps(version)+");\n")
    cmd=[sys.executable,"-m","scanner","state",str(source_root),"--instance-state",str(folder/"state.json"),
         "--config",str(folder/"build.json"),"--queries",str(folder/"queries.json"),"--solc-js",str(wrapper)]
    result=subprocess.run(cmd,cwd=SCANNER,capture_output=True,text=True)
    if result.returncode:
        raise ValueError(f"{cid}: {result.stderr}")
    out=json.loads(result.stdout)
    for target,row in zip(expected,out["reads"],strict=True):
        if target is None:
            assert row["status"]=="unknown", (cid,row)
        else:
            assert row["status"]=="known" and row["target"]==target, (cid,row)
            assert row["address"]==out["instances"][target]
    return dict(case_id=cid, compiler=version, config_sha256=fingerprint(folder/"build.json"),
                state=spec, reads=out["reads"])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--write",action="store_true",help="保存一份新的本地验收记录")
    parser.add_argument("--export-gym",type=Path,help="在新的本地目录生成 GYM 条件配置示例")
    args=parser.parse_args()
    if args.export_gym:
        args.export_gym.mkdir(exist_ok=False,parents=True)
        sample(GYM,"0.8.12",args.export_gym.resolve(),simulated_pool=True)
        print(args.export_gym.resolve())
        return
    if not args.write:
        manifest = read(HERE/"manifest.json")
        for path,expected in manifest["pinned_files"].items():
            assert fingerprint(ROOT/path) == expected, path
        registry = manifest["registry"]
        raw = gzip.decompress((ROOT/registry["snapshot"]).read_bytes())
        assert sha256(raw).hexdigest() == registry["sha256"]
        registered = {case["case_id"] for case in json.loads(raw)["cases"] if case["status"]=="classified"}
        assert all(cid in registered for cid,_ in CASES)
    results=[]
    with TemporaryDirectory() as tmp:
        for cid,version in CASES:
            path=Path(tmp)/cid
            path.mkdir()
            results.append(sample(cid,version,path))
        paired=Path(tmp)/"gym-alternative"
        paired.mkdir()
        results.append(sample(GYM,"0.8.12",paired,simulated_pool=True))
    if args.write:
        save(HERE/"results.json",results)
    else:
        assert results == read(HERE/"results.json")
    counts = [row["status"] for item in results for row in item["reads"]]
    print(f"{len(CASES)} case directories, {len(results)} scenarios; {counts.count('known')} known, {counts.count('unknown')} unknown")


if __name__=="__main__":
    main()
