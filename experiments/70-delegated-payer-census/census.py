"""Recompute the frozen dataset's workload, then join separate evaluation records."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "69-token-debit-census"
sys.path.insert(0, str(PREVIOUS))
from cohort import load_cohort, ROOT
from flow import assess_source

GROUPS = ("registered", "runtime", "comparable67")
METRICS = ("public_mutable", "fixed_payment", "parameter_payer")
SALT = "exp70/sample-v1|"


def encode(data):
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def analyze(unit):
    raw = (ROOT / unit["paths"][0]).read_bytes()
    assert sha256(raw).hexdigest() == unit["sha"]
    return assess_source(raw.decode(), unit["dependency_only"], unit["names67"])


def distribution(values):
    values = sorted(values)
    return dict(total=sum(values), mean=round(statistics.mean(values), 3), median=statistics.median(values),
                p90=values[math.ceil(.90 * len(values)) - 1], maximum=max(values),
                projects_with_candidates=sum(v > 0 for v in values))


def collect(cohort):
    tables = {g: defaultdict(dict) for g in GROUPS}
    sample = defaultdict(list)
    seen = {}
    with ProcessPoolExecutor(max_workers=3) as workers:
        for unit, rows in zip(cohort["units"], workers.map(analyze, cohort["units"]), strict=True):
            project = unit["project"]
            for group, enabled in zip(GROUPS, (True, unit["runtime_active"], unit["active"]), strict=True):
                if enabled:
                    tables[group][project]
            for entry in rows:
                key = (entry["declaration"], entry["digest"])
                data = {k:v for k,v in entry.items() if k != "comparable"}
                located = dict(**data, project=project, path=unit["paths"][0], sha=unit["sha"])
                seen[(project, unit["sha"], entry["declaration"], entry["start"])] = located
                payer = any(e["payer"].startswith("#") for e in entry["effects"])
                evidence = dict(public_mutable=True, fixed_payment=bool(entry["effects"]), parameter_payer=payer)
                for group, enabled in zip(GROUPS, (True, unit["runtime_active"], unit["active"] and entry["comparable"]), strict=True):
                    if enabled:
                        flags = tables[group][project].setdefault(key, set())
                        flags.update(k for k, v in evidence.items() if v)
                if unit["runtime_active"] and payer:
                    sample_id = sha256((SALT + "|".join((project,*key))).encode()).hexdigest()
                    sample[sample_id].append(located)
    result = {}
    precedent = json.loads((PREVIOUS/"results.json").read_text())
    for group, projects in tables.items():
        by_project = {p: {k:sum(k in flags for flags in entries.values()) for k in METRICS}
                      for p, entries in projects.items()}
        assert set(by_project) == set(precedent[group]["projects"])
        for p, counts in by_project.items():
            assert counts["public_mutable"] == precedent[group]["projects"][p]["mutable"], (group,p,counts)
        result[group] = dict(projects=by_project, distributions={k:distribution([row[k] for row in by_project.values()]) for k in METRICS})
    assert len(sample) == result["runtime"]["distributions"]["parameter_payer"]["total"]
    fixed_sample = []
    for sample_id in sorted(sample)[:12]:
        candidates = sorted(sample[sample_id], key=lambda e:(e["sha"],e["start"]))
        # Preserve evidence from one concrete in-scope source context, with an explicit variant count.
        fixed_sample.append(dict(id=sample_id, source_variants=len(candidates), **candidates[0]))
    return result, fixed_sample, seen


def artifacts(cohort):
    data, sample, observed = collect(cohort)
    from evaluate import evaluate
    evaluation = evaluate(observed, HERE/"oracle.json")
    files = [HERE/n for n in ("PROTOCOL.md", "census.py", "flow.py", "syntax_facts.py", "evaluate.py", "oracle.json")]
    files.extend(PREVIOUS/n for n in ("cohort.py","solidity.py","accounting.py","results.json"))
    manifest = dict(experiment=70, registry_version=cohort["registry_version"], registry_snapshot=cohort["registry_snapshot"],
                    registry_sha256=cohort["registry_sha256"], scope=cohort["summary"], sources=cohort["units"],
                    question="固定代扣业务中由入口形参指定付款人的结构候选量、七项已登记机制的保留与合法边界",
                    model=None, prompt=None, budget="全冻结源单元，本地三个进程，零模型、零链上交互",
                    protocol="PROTOCOL.md", evaluation="源码枚举后连接冻结的入口、付款人和付款语句；在研候选按固定盐抽12项",
                    input_hashes={str(p.relative_to(ROOT)):digest(p) for p in files})
    return {"manifest.json":manifest, "results.json":data, "sample.json":sample, "evaluation.json":evaluation}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="create the experiment's artifacts")
    parser.add_argument("--output-dir", type=Path, default=HERE)
    args=parser.parse_args()
    for name, data in artifacts(load_cohort()).items():
        output=args.output_dir/name
        if args.write:
            output.write_text(encode(data))
        elif output.read_text() != encode(data):
            raise ValueError(f"result changed: {name}")
        print(name, digest(output))

if __name__=="__main__":
    main()
