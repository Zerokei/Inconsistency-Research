"""Load only the pinned build, typed declarations and applicable deployment inputs."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

from lowering import Path as GraphPath


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ARCHIVE = ROOT / "experiments/303-scanner-037-full-rescan"
PROVENANCE = ROOT / "experiments/98-babyswap-mining-evidence/provenance"


def read(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def mining_binding(sources, compiler, layout):
    record = read(PROVENANCE / "binding.json")
    verified = read(PROVENANCE / "sourcify.json.gz")
    runtime = gzip.decompress((PROVENANCE / "runtime.bin.gz").read_bytes())
    assert digest(runtime) == record["runtime_sha256"]
    for field in ("onchainBytecode", "recompiledBytecode"):
        assert runtime == bytes.fromhex(verified["runtimeBytecode"][field][2:])
    assert record["network"] == 56 and int(verified["chainId"]) == record["network"]
    assert record["historical_block"] == 21811979 and record["storage_slot"] == 1
    assert record["router"] == layout["deployed"]
    stored = [v for v in compiler["storage"]["storage"] if v["label"] == "swapMining"]
    assert len(stored) == 1 and int(stored[0]["slot"]) == record["storage_slot"] and stored[0]["offset"] == 0
    assert compiler["declarations"][str(stored[0]["astId"])] == ["BabyBaseRouter.swapMining", "state"]
    assert compiler["storage"]["types"][stored[0]["type"]]["label"] == "address"
    assert record["consumer"].lower() == verified["address"].lower()
    assert int(record["storage_response"], 16) == int(record["consumer"], 16)
    unit = "contracts/farm/SwapMining.sol"
    assert verified["sources"][unit]["content"] == sources[unit]
    return dict(receiver="ref[BabyBaseRouter.swapMining]", interface="ISwapMining.swap",
                implementation="SwapMining.swap", block=record["historical_block"], address=record["consumer"])


def paths(project, spec):
    binary = ROOT / project["binary"]
    assert digest(binary.read_bytes()) == project["binary_sha256"]
    raw = {}
    for unit in project["sources"]:
        sha = unit["sha256"]
        if "source_path" in unit:
            source = (ROOT / unit["source_path"]).read_bytes()
        else:
            source = gzip.decompress((ARCHIVE / "sources" / sha[:2] / (sha + ".gz")).read_bytes())
        assert digest(source) == sha, unit["path"]
        raw[unit["path"]] = source.decode()
    payload = dict(binary=str(binary), version=project["version"], settings=project["settings"],
                   sources={u: {"content": s} for u, s in raw.items()}, retain=spec["bodies"], layout=spec.get("layout"))
    output = subprocess.run(["node", HERE / "compile.cjs"], input=json.dumps(payload),
                            text=True, capture_output=True, check=False)
    if output.returncode:
        raise RuntimeError(output.stderr[-3000:])
    compiler = json.loads(output.stdout)
    production = {u["path"] for u in project["sources"] if u["role"] == "production"}
    for entry in spec["entries"]:
        assert compiler["bodies"][entry["entry"]]["unit"] in production
        binding = None
        if "binding" in entry:
            assert entry["binding"] == "baby_mining"
            binding = mining_binding(raw, compiler, spec["layout"])
        yield entry["id"], GraphPath(compiler, raw, spec, entry, binding)
