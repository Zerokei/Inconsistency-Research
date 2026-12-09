"""Read the registered, content-identified front end independently of test labels."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PARENT = HERE.parent / "314-role-graph-local-account-index"
sys.path.insert(0, str(PARENT))
from detect import BASE, build_graph
from corpus import canonical, read, save, sha, source_bytes
from run import CACHE


def fingerprint(path):
    return sha(path.read_bytes())


def require_digest(path, expected):
    if fingerprint(path) != expected:
        raise ValueError(f"Input changed: {path}. Rebuild and register this front-end version.")


def profiles():
    lock = read(HERE/"manifest.json")
    require_digest(ROOT/lock["project_inputs"], lock["project_inputs_sha256"])
    require_digest(ROOT/lock["cohort"], lock["cohort_sha256"])
    if read(ROOT/"datasets/cohorts/current.json")["cohort_sha256"] != lock["cohort_sha256"]:
        raise ValueError("The active cohort changed; register a new input panel.")
    for path, expected in lock["frontend"].items():
        require_digest(ROOT/path, expected)
    builds = read(ROOT/lock["project_inputs"])
    graphs = read(BASE/"artifact-hashes.json")
    for job,entry in builds.items():
        for profile in entry["profiles"]:
            n = profile["number"]
            rel = f"runs/{job}/{n:02}-graph.json.gz"
            require_digest(BASE/rel, graphs[rel])
            yield job, profile, read(BASE/rel)


def entries():
    for job,profile,graph in profiles():
        for gi,group in enumerate(graph["groups"]):
            for ei,entry in enumerate(group["entries"]):
                yield (job,profile["number"],gi,ei), entry, group.get("state",{}), profile


def broad_pair(ir):
    """A necessary condition for 314, including mismatched frames, guards and accounts."""
    slots = {}
    for effect in ir["effects"]:
        slot = effect.get("slot")
        if not slot or effect["op"] not in ("add","subtract"):
            continue
        if sum(t.startswith(("address","contract ")) for t,_ in slot["seg"]) >= 2:
            ops = slots.setdefault(slot["id"],set())
            ops.add(effect["op"])
            if len(ops) == 2:
                return True
    return False
