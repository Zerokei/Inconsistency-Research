"""Recover original request bytes from frozen Scanner source locations and validate every wire fingerprint."""
from functools import lru_cache
from pathlib import Path
import gzip
import json
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
BASE = EX / "337-full-cohort-graph"
sys.path.insert(0, str(BASE))
import score as baseline
from scan import profile_table, read, canonical, PREVIOUS
from scanner.authorization.decider import QUESTION
from scanner.review import DEC_MODEL, DEC_VERSION, ENDPOINTS, atomic
from scanner.routing_review import request_bytes
from scanner.source import digest


@lru_cache(maxsize=128)
def source(key, path):
    raw = (ROOT/path).read_bytes() if path else gzip.decompress(
        (EX/"303-scanner-037-full-rescan/sources"/key[:2]/(key+".gz")).read_bytes())
    assert digest(raw) == key
    return raw


def body_for(target):
    return dict(model=DEC_MODEL, state=dict(target=target), questions=QUESTION)


def write(path, obj):
    atomic(path, (json.dumps(obj, ensure_ascii=False, indent=2)+"\n").encode())


def prepare():
    old = baseline.join(read(BASE/"runs-new.json.gz"))
    status = {}
    packets = {}
    table = profile_table()
    for profile, run in old.items():
        units = {u["path"]:u for u in table[profile]["sources"]}
        for req in run["semantic_requests"]:
            assert status.setdefault(req["request_sha256"],req["status"]) == req["status"]
        for row in run["entries"]:
            for s in row["semantic_sites"]:
                if s["status"] != "missing_receipt":
                    continue
                assert s.get("kind") is None
                file, _, _, start, end = s["at"]
                unit = units[file]
                raw = source(unit["sha256"], unit.get("source_path"))[start:end].decode().strip()
                target = " ".join(line.split("//")[0].strip() for line in raw.splitlines()).rstrip(";")+";"
                wire = request_bytes("decider",body_for(target))
                key = digest(wire)
                assert key == s["request_sha256"]
                assert packets.setdefault(key,target) == target
    assert set(packets) == {k for k,v in status.items() if v=="missing_receipt"}
    assert (len(status),len(packets)) == (662,656)
    write(HERE/"requests.json", dict(sorted(packets.items())))
    write(HERE/"manifest.json", dict(experiment=338, registry_version=412, cohort_revision=2,
        cohort_sha256=read(BASE/"manifest.json")["cohort_sha256"],
        source_profiles_sha256=read(BASE/"manifest.json")["source_profile_archive_sha256"],
        implementation_sha256=read(BASE/"manifest.json")["implementation_sha256"],
        baseline_scoring_sha256=digest((BASE/"results.json").read_bytes()),
        model=DEC_MODEL, response_model=DEC_VERSION, endpoint=ENDPOINTS["decider"][0],
        budget_unique_missing=len(packets), request_file_sha256=digest((HERE/"requests.json").read_bytes()),
        prompt_sha256=digest(canonical(QUESTION)),
        evaluation="同一批 100 个纯源码配置，按 337 原根因条件和执行宿主字节码逐根因去重，并复核前后差异。"))
    write(HERE/"checkpoint.json",dict(stage="requests_verified",expected=len(packets),completed=0))
    print(len(packets),"unique verified missing requests")


if __name__ == "__main__":
    prepare()
