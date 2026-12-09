"""Collect fixed ordinary-test fragments and bind receiver bodies to source releases."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import tarfile

HERE = Path(__file__).resolve().parent
EX = HERE.parent
BRIDGE = EX / "09-authorization-obligations/runs/20261022T143552Z-paired-pilot/acquisition/shared/decent/7f90fd4489551b69c20d11eeecb17a3f564afb18"
RELEASES = {
    "bridge": ("decentxyz/decent-bridge","7f90fd4489551b69c20d11eeecb17a3f564afb18"),
    "utb": ("code-423n4/2024-01-decent","011f62059f3a0b1f3577c8ccd1140f0cf3e7bb29"),
    "vader": ("code-423n4/2021-04-vader","3041f20c920821b89d01f652867d5207d18c8703"),
}
# Developer-selected ordinary workflows. Every matched packet in a project receives
# the same book, including evidence for the upstream and independent service.
PASSAGES = {
    "vader": [
        ("vader-protocol/test/3_router.js",32,43),("vader-protocol/test/3_router.js",90,110),
        ("vader-protocol/test/5_rewards.js",90,105),("vader-protocol/test/10_lend.js",103,113),
        ("vader-protocol/test/9_synths.js",99,127),("vader-protocol/test/9_synths.js",160,169)],
    "bridge": [
        ("test/DecentEthRouterEth2Eth.t.sol",16,23),("test/DecentEthRouterEth2Eth.t.sol",45,60),
        ("test/common/AliceAndBobScenario.sol",60,105),("test/common/RouterActions.sol",51,101)],
    "utb": [
        ("test/UTBExactOutRoutesTestEth2Eth.t.sol",196,231),("test/helpers/UTBCommonAssertions.sol",19,40),
        ("test/helpers/XChainDecentBridgeActions.sol",44,46),("test/helpers/XChainDecentBridgeActions.sol",507,530)],
}
PRODUCTION = {
    "vader":["vader-protocol/contracts/Pools.sol","vader-protocol/contracts/Vader.sol"],
    "bridge":["src/DecentEthRouter.sol","lib/solidity-examples/contracts/token/oft/v2/BaseOFTV2.sol"],
    "utb":["src/UTB.sol"],
}
def sha(data):
    return hashlib.sha256(data).hexdigest()

def corpus(vader, tree, utb_archive):
    project_tests = {}
    production = {}
    meta = {}
    inputs = {}
    audit147 = json.loads((EX / "147-vader-synth-redemption-spec/manifest.json").read_bytes())
    pinned_tree = json.loads(tree.read_bytes())
    if pinned_tree["sha"] != RELEASES["utb"][1] or pinned_tree["truncated"]:
        raise ValueError("UTB tree identity")
    blobs = {b["path"]:b["sha"] for b in pinned_tree["tree"] if b["type"] == "blob"}
    pinned_bridge = json.loads((BRIDGE / "snapshot.provenance.json").read_bytes())
    assert pinned_bridge["revision"] == RELEASES["bridge"][1]
    bridge_digests = {f["path"]:f["sha256"] for f in pinned_bridge["files"]}
    with tarfile.open(utb_archive) as tar:
        prefix = f'2024-01-decent-{RELEASES["utb"][1]}/'
        for suite in RELEASES:
            names = sorted({name for name,_,_ in PASSAGES[suite]} | set(PRODUCTION[suite]))
            if suite == "vader":
                names = sorted(set(names) | {n for n in audit147["upstream_sha256"] if n.startswith("vader-protocol/test/")})
            for name in names:
                if suite == "vader":
                    raw = (vader / name).read_bytes()
                    if name in audit147["upstream_sha256"] and sha(raw) != audit147["upstream_sha256"][name]:
                        raise ValueError(name)
                elif suite == "bridge":
                    raw = (BRIDGE / name).read_bytes()
                    if name in bridge_digests and sha(raw) != bridge_digests[name]:
                        raise ValueError(name)
                else:
                    raw = tar.extractfile(prefix + name).read()
                    git_blob = b"blob " + str(len(raw)).encode() + b"\0" + raw
                    if hashlib.sha1(git_blob).hexdigest() != blobs[name]:
                        raise ValueError(name)
                inputs[(suite,name)] = raw
        for suite, (repo,commit) in RELEASES.items():
            project_tests[suite] = []
            for j,(name,start,end) in enumerate(PASSAGES[suite],1):
                lines = inputs[suite,name].decode().splitlines(keepends=True)
                if not 1 <= start <= end <= len(lines):
                    raise ValueError((name,start,end))
                excerpt = ''.join(lines[start-1:end])
                project_tests[suite].append(dict(id=f"{suite}-{j:02d}",source=excerpt))
                meta[f"{suite}-{j:02d}"] = dict(repository=repo,commit=commit,path=name,start_line=start,end_line=end,
                                                sha256=sha(inputs[suite,name]),excerpt_sha256=sha(excerpt.encode()))
            production[suite] = {n:inputs[suite,n] for n in PRODUCTION[suite]}
    prior = EX / "149-receiver-declaration-evidence"
    packets = json.loads(gzip.decompress((prior / "packets.json.gz").read_bytes()))
    queue = json.loads((EX / "134-receiver-decider-apply/results.json").read_bytes())["queues_by_project"]
    project = {task:g["project_id"] for g in queue for task in g["queued"]}
    bindings = {}
    for p in packets:
        group = project[p["id"]]
        if group not in {"vader","decent"}:
            continue
        entry, = [e for e in p["evidence"] if "receiver_entry" in e["roles"]]
        body = entry["source"].encode()
        suites = ("bridge","utb") if group == "decent" else ("vader",)
        matches = [(k,n,raw) for k in suites for n,raw in production[k].items() if raw.count(body) == 1]
        if len(matches) == 1:
            k,n,raw = matches[0]
            bindings[p["id"]] = dict(project=group,suite=k,path=n,file_sha256=sha(raw),
                                     offset=raw.index(body),body_sha256=sha(body),test_suites=suites)
    counts = Counter()
    for (suite,name),raw in inputs.items():
        if suite == "vader" and name.startswith("vader-protocol/test/"):
            # Only executable JS tokens outside strings and comments, not test titles.
            tokens = re.sub(rb"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""",b" ",raw)
            counts.update(f"{a.decode()}.{b.decode()}" for a,b in re.findall(
                rb"\b(router|pools)\s*\.\s*(addLiquidity|sync)\s*\(",tokens))
    return dict(releases=RELEASES,inputs={f"{k}/{n}":sha(raw) for (k,n),raw in inputs.items()},
                vader_call_counts=counts,metadata=meta,bindings=bindings,passages=project_tests)

if __name__ == "__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action",choices=("build","verify"))
    ap.add_argument("--vader",type=Path,required=True)
    ap.add_argument("--utb-tree",type=Path,required=True)
    ap.add_argument("--utb-archive",type=Path,required=True)
    args=ap.parse_args()
    data=json.dumps(corpus(args.vader,args.utb_tree,args.utb_archive),ensure_ascii=False,indent=2)+"\n"
    if args.action=="build":
        with (HERE/"evidence.json").open("x") as f:f.write(data)
    elif (HERE/"evidence.json").read_text()!=data:
        raise ValueError("Frozen source evidence differs")
