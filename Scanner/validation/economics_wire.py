"""Rebuild and attribute the E3 packet differences found by economics_full.py."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from economics import digest, pretty, wire
from economics_full import compile_inputs
from frozen import HOME_DIR, compilers, read
from scanner import economic_credit


def historical(exp, unit, directory):
    directory.mkdir()
    command = ["node", "--require", str(exp / "248-economic-credit-corpus/capture.cjs"),
               str(exp / "247-economic-credit-targets/detector.cjs")]
    ran = subprocess.run(command, cwd=exp.parent, input=pretty(dict(units=[unit], contexts=True)),
                         capture_output=True, check=True, env={**os.environ, "E3_CAPTURE": str(directory)})
    result, = json.loads(ran.stdout)
    return result


def build(entry, siblings, lines):
    refs = list(entry["docs"])
    docs = {k: v for _, r in siblings for k, v in r.get("fragments", {}).items()}
    compatible = []
    for effect in entry["effects"]:
        if effect["kind"] not in {"external_issuance", "share_deposit"}:
            continue
        receiver = effect.get("receiver_type", "").removeprefix("contract ")
        for other, result in siblings:
            for impl in result.get("implementations", {}).get(effect["signature"], []):
                if receiver in other["production"] and receiver != impl["host"]:
                    continue
                compatible.append(dict(at=effect["line"], host=impl["host"], documents=impl["docs"]))
                refs.extend(impl["docs"])
    return economic_credit.task(entry, docs, refs, compatible, lines)


FRAGMENT = re.compile(r"([0-9a-f]{12}:(?:\d+|policy)):\d+")


def stable_fragment_ids(value):
    if isinstance(value, str):
        match = FRAGMENT.fullmatch(value)
        return match[1] if match else value
    if isinstance(value, list):
        return [stable_fragment_ids(v) for v in value]
    if isinstance(value, dict):
        return {k: stable_fragment_ids(v) for k, v in value.items()}
    return value


def diff_fields(frozen, local):
    fields = [k for k in sorted((frozen.keys() | local.keys()) - {"observations"}) if frozen.get(k) != local.get(k)]
    a, b = frozen["observations"], local["observations"]
    fields.extend("observations." + k for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k))
    return fields


def joint_scope(exp, units, indexes, temporary):
    archive = read(exp / "192-business-config-project-ast/manifest.json")
    targets = {t["source_sha256"]: t for t in archive["targets"]}
    contexts = {e["entrypoint_sha256"]: e for e in read(exp / "11-actaint-buggy-batch/plan.complete-v2.json")["entries"] if e.get("source_dir")}
    plan = [(units[i], compile_inputs(exp.parent, units[i], archive, targets, contexts, temporary / ("archive-" + str(i))))
            for i in indexes if units[i]["production"]]
    versions = {data[2] for _, data in plan}
    if len(versions) != 1:
        return {}, "different_pinned_compilers"
    version, = versions
    self_remappings = [tuple(data[3].get("remappings", [])) for _, data in plan]
    if len(set(self_remappings)) != 1:
        return {}, "different_project_remappings"
    contracts, dependencies, sections = {}, set(), {}
    project = temporary / "joint-src"
    for unit, (source, main, _, _, imported) in plan:
        root = source.parent if source.is_file() else source
        contracts[main] = unit["production"]
        dependencies.update(imported)
        sections[main] = [dict(s, sha256=unit["sha"]) for s in (unit.get("target_scope") or {}).get("dependency_only_sections", [])]
        for name in [main, *imported]:
            raw = (root / name).read_bytes()
            path = project / name
            if path.is_file() and path.read_bytes() != raw:
                return {}, "incompatible_source_paths"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
    config, output = temporary / "joint.json", temporary / "joint-run"
    config.write_bytes(pretty(dict(production=list(contracts), contracts=contracts, dependencies=sorted(dependencies - set(contracts)),
                                   dependency_only_sections=sections, remappings=self_remappings[0])))
    module = compilers(exp.parent)[version]
    command = [sys.executable, "-m", "scanner", "scan", str(project), "--static-only", "--detectors", "E3",
               "--config", str(config), "--output", str(output), "--solc-js", str(module)]
    subprocess.run(command, cwd=HOME_DIR, capture_output=True, check=True)
    report = read(output / "report.json")
    return {(r["contract"], r["entry"], r["line"]): r["task"] for r in report["detectors"]["E3"]["items"] if r.get("task")}, None


def compare_group(exp, units, indexes, differences):
    with TemporaryDirectory(prefix="scanner-economic-frozen-wire-") as temp:
        temp = Path(temp)
        archived = {j: historical(exp, units[j], temp / str(j)) for j in indexes}
        packed = []
        joint = None
        for record in differences:
            row = record["row"]
            j = row["unit"]
            paths = {}
            for i in [*indexes, j]:
                for p in (temp / str(i)).glob("*.index"):
                    paths[p.stem[:12]] = str(p.with_suffix(""))
            lines = {k: Path(p + ".sol").read_bytes().decode().splitlines() for k, p in paths.items()}
            entry, = [e for e in archived[j]["candidates"] if (e["host"], e["signature"], e["line"]) ==
                      (row["host"], row["entry"], row["line"])]
            assert digest(pretty(entry["effects"])) == row["effects_sha256"], (row["host"], row["line"])
            packet = build(entry, [(units[i], archived[i]) for i in indexes], lines)
            bound = subprocess.run(["node", str(exp / "248-economic-credit-corpus/bind.cjs")], cwd=exp.parent,
                                   input=pretty(dict(sources=paths, packets=[packet])), capture_output=True, check=True)
            original, = json.loads(bound.stdout)
            original = original["packet"]
            assert digest(wire("E3", original, 20_000)) == row["wire_20000"], (row["host"], row["line"])
            actual = record["actual"]["task"]
            fields = diff_fields(stable_fragment_ids(original), stable_fragment_ids(actual))
            declarations = original["observations"]["compiler_declarations"]
            declaring_source, = [f["source_sha256"] for f in declarations["files"] if f["file"] == declarations["entry"]["file"]]
            details = dict(unit=j, source_sha256=row["source_sha256"], host=row["host"], entry=row["entry"],
                           line=row["line"], original_wire=row["wire_20000"], local_wire=row["actual_wire_20000"],
                           declaring_source=declaring_source,
                           context_difference_fields=fields,
                           historical_compatible=len(original["observations"]["compatible_implementations"]),
                           local_compatible=len(actual["observations"]["compatible_implementations"]),
                           classification="compiler_fragment_ids_only" if not fields else "packet_context_changed")
            if fields and details["historical_compatible"] > details["local_compatible"]:
                if joint is None:
                    joint = joint_scope(exp, units, indexes, temp)
                alternative, reason = joint
                packet = alternative.get((row["host"], row["entry"], row["line"]))
                if packet:
                    diffs = diff_fields(stable_fragment_ids(original), stable_fragment_ids(packet))
                    details.update(joint_wire=digest(wire("E3", packet, 20_000)), joint_context_difference_fields=diffs)
                    if not diffs:
                        details["classification"] = "equivalent_with_joint_project"
                elif reason:
                    details["joint_context_blocker"] = reason
            packed.append(details)
        return packed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("research_repository", type=Path)
    parser.add_argument("full_run", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    exp = args.research_repository.resolve() / "experiments"
    units = read(exp / "215-entitlement-credit/census.json")

    def group(index):
        unit = units[index]
        return unit["project"], Path(unit["path"]).parent

    groups = {}
    for file in (args.full_run / "differences").glob("*.json"):
        for record in read(file):
            row = record["row"]
            if row["detector"] == "E3" and row["wire_status"] == "changed":
                groups.setdefault(group(row["unit"]), []).append(record)
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(compare_group, exp, units, [i for i in range(len(units)) if group(i) == scope], records)
                for scope, records in groups.items()]
        results = [row for job in jobs for row in job.result()]
    counts = dict(Counter(r["classification"] for r in results))
    args.output.write_bytes(pretty(dict(model_calls=0, counts=counts, entries=results)))
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
