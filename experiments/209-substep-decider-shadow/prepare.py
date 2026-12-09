"""Build shadow Decisions requests from the typed static inventory; no reference labels."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import gzip
import json
import os
import subprocess

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "208-public-substep-scan"
MODEL = "perplexity/pplx-decider-v1.3:free"


def read(path):
    return json.loads(path.read_bytes())


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def freeze(path, raw):
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError(f"Frozen artifact changed: {path}")
    else:
        path.write_bytes(raw)


def compile_case(spec):
    p = subprocess.run(["node", str(HERE / "fragments.cjs")], input=encoded(spec),
                       stdout=subprocess.PIPE, check=True)
    return json.loads(p.stdout)


def main():
    manifest = read(BASE / "r247/manifest.json")
    inventory = read(BASE / "r247/inventory.json")
    selections = defaultdict(list)
    for key, row in inventory.items():
        for item in row["occurrences"]:
            selections[item["case_id"]].append(dict(key=key, contract=row["contract"], name=row["name"], **item))
    specs = [dict(spec=c, selections=selections[c["case_id"]]) for c in manifest["cases"] if c["case_id"] in selections]
    variants = defaultdict(list)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for group in pool.map(compile_case, specs):
            for frag in group:
                key = frag.pop("key")
                frag.pop("path")
                if frag not in variants[key]:
                    variants[key].append(frag)
    assert set(variants) == set(inventory) and len(inventory) == 136
    questions = read(HERE / "questions.json")
    cohort, requests = {}, {}
    for key, row in sorted(inventory.items()):
        # Identical source fragments are shared across overlapping source packages.
        blocks, contexts = [], []
        for variant in variants[key]:
            ids = []
            for block in variant["definitions"]:
                if block not in blocks:
                    blocks.append(block)
                ids.append(blocks.index(block))
            contexts.append({k:v for k,v in variant.items() if k != "definitions"} | {"fragment_indices":ids})
        state = {"contract":row["contract"], "child":row["name"], "contexts":contexts, "fragments":blocks,
                 "scope":"Registered source excerpts; two levels of same-source declaration references. Other implementations, readers and dynamic bindings may be absent."}
        requests[key] = dict(model=MODEL, state=state, questions=questions)
        cohort[key] = dict(group="substep", contract=row["contract"], entry=row["name"],
                           request_sha256=sha256(encoded(requests[key])).hexdigest())
    freeze(HERE / "cohort.json", encoded(cohort))
    freeze(HERE / "requests.json.gz", gzip.compress(encoded(requests),mtime=0))
    files = [HERE / f for f in ("requests.json.gz","cohort.json","questions.json","fragments.cjs","prepare.py","run.py")]
    files += [BASE / "r247" / f for f in ("manifest.json","inventory.json")]
    files += [BASE / "registry-247.json.gz", HERE.parent / "186-business-config-decider/run.py",
              HERE.parent / "118-source-authorization-screening/decider.py"]
    freeze(HERE / "manifest.json", encoded(dict(experiment=209,registry_version=247,
           registry_sha256=manifest["registry_sha256"], scope="136 typed child identities; all recorded parent occurrences",
           question="How many negative controls, known positives and Taint tasks would this shadow gate defer?",
           evaluation="Reference labels joined only after classification; each static child represents one Taint task.",
           budget=dict(unique_requests=136,paid_fallback=False,semantic_retries=0,taint_calls=0),
           routing="Shadow only. All candidates are eligible for Taint; compliant/out_of_scope are hypothetical deferrals.",
           model=MODEL, endpoint="https://openrouter.ai/api/alpha/decisions",
           response_version="perplexity/pplx-decider-v1.3-20261112",
           sha256={os.path.relpath(f,HERE):sha(f) for f in files})))
    print("frozen",len(requests),"requests; max bytes",max(len(encoded(r)) for r in requests.values()))


if __name__ == "__main__":
    main()
