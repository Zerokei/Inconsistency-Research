"""Replay the full archived E1, E2 and E3 selection with local source and compilers."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from economics import digest, pretty, wire
from economics_contexts import archive_project, captured_project
from frozen import HOME_DIR, compilers, read
from scanner.review import review


def identity(row):
    return row["detector"], row["source_sha256"], row["host"], row["entry"], row["line"]


def cohorts(exp, units):
    direct = exp / "220-direct-debit"
    shared = exp / "234-economic-taint-regression"
    replay = exp / "238-economic-taint-budget-replay"
    tasks = read(shared / "inputs.json")
    later = read(replay / "manifest.json")["requests"]
    from_regression = {(r["sha256"], r["host"], r["entry"]): r["task"]
                       for r in read(shared / "inventory.json") if r["family"] == "debit"}
    by_hash = {u["sha"]: i for i, u in enumerate(units)}
    for item, queue in zip(read(direct / "manifest.json")["samples"], read(direct / "candidates.json"), strict=True):
        sha, host, signature = (item[k] for k in ("sha256", "host", "signature"))
        task = from_regression.get((sha, host, signature))
        assert bool(task) == bool(queue["candidates"]), (host, signature)
        detail = dict(unit=by_hash[sha], source_sha256=sha, detector="E1", group="debit_panel",
                      host=host, entry=signature, line=queue["entry"]["source"]["start_line"],
                      effects=len(queue["candidates"]), candidates=queue["candidates"])
        if task:
            old = read(shared / "receipts" / (task + ".json"))
            assert old["request_sha256"] == digest(wire("E1", tasks[task], 4_000)), task
            detail.update(wire_4000=old["request_sha256"], wire_20000=digest(wire("E1", tasks[task], 20_000)),
                          receipt_budget=20_000 if task in later else 4_000, archived_task=task)
            if task in later:
                assert detail["wire_20000"] == later[task]["request_sha256"], task
        yield detail

    for detector, archive in [("E2", "251-order-corpus/verified-comparison.json"),
                              ("E3", "248-economic-credit-corpus/comparison.json")]:
        inventory = read(exp / archive)
        for row in inventory["entries"]:
            detail = row.get("new")
            if not detail:
                continue
            index = row["unit"]
            sha = row.get("declaring_source") or row["source"]
            yield dict(unit=index, source_sha256=sha, detector=detector, group=row.get("group", "production"),
                       host=row["host"], entry=row["entry"], line=row["line"], effects=detail.get("effects"),
                       effects_sha256=detail["effects_sha256"], wire_20000=detail.get("request"),
                       wire_4000=detail.get("historical_budget_request"), archived_unbuilt=detail.get("error"),
                       receipt_budget=20_000 if row.get("identical_receipt") or detail.get("request") in inventory["queue"]
                       else 4_000 if row.get("historical_budget_receipt") else None)


def compile_inputs(repo, unit, archive, targets, contexts, temporary):
    sha = unit["sha"]
    original = repo / unit["path"]
    assert digest(original.read_bytes()) == sha, original
    if unit["compilation_sources"] == [sha]:
        return original, original.name, unit["version"], {}, []
    if sha in targets:
        source, primary, compiler, settings, candidates = archive_project(repo, temporary, archive, targets[sha])
    else:
        source, primary, compiler, settings, candidates = captured_project(repo / "experiments", contexts[sha])
    required = set(unit["compilation_sources"])
    hashes = {p: digest((source / p).read_bytes()) for p in candidates}
    selected = {p: h for p, h in hashes.items() if h in required}
    assert selected[primary] == sha and set(selected.values()) == required, primary
    return source, primary, compiler.split("+")[0], settings, sorted(set(selected) - {primary})


def compare(frozen, item):
    detector = frozen["detector"]
    summary = {k: v for k, v in frozen.items() if k != "candidates" and v is not None}
    expected = detector != "E1" or bool(frozen["effects"])
    summary["candidate"] = ("matched" if expected else "unexpected") if item else ("missing" if expected else "agreed_empty")
    if not item:
        return summary
    packet = item.get("task")
    if detector == "E1":
        actual = item["evidence"]["candidates"]
        effects_match = actual == frozen["candidates"]
    else:
        actual = item["evidence"]["effects" if detector == "E3" else "candidates"]
        effects_match = digest(pretty(actual)) == frozen["effects_sha256"]
    summary.update(effects_count=len(actual), effects_status="byte_exact" if effects_match else "changed")
    if not packet:
        summary["wire_status"] = "archived_unbuilt" if frozen.get("archived_unbuilt") else item.get("disposition", "missing_task")
        if item.get("context_error"):
            summary["context_error"] = item["context_error"]
        return summary
    status, stages, _ = review(detector, item, cache=None, live=False)
    stage, = stages
    assert status == "missing_receipt" and stage["stage"] == "taint"
    summary["actual_wire_20000"] = stage["request_sha256"]
    summary["wire_status"] = "byte_exact" if summary["actual_wire_20000"] == frozen.get("wire_20000") else "changed"
    return summary


def scan(repo, unit, records, output, modules, archive, targets, contexts):
    target = output / (unit["sha"] + ".json")
    sections = (unit.get("target_scope") or {}).get("dependency_only_sections", [])
    detectors = sorted({r["detector"] for r in records})
    hosts = sorted(set(unit["production"]) | {r["host"] for r in records if r["detector"] in {"E1", "E2"}})
    scopes = [(detectors, hosts)]
    if "E3" in detectors and set(hosts) != set(unit["production"]):
        scopes = [(list(set(detectors) - {"E3"}), hosts), (["E3"], unit["production"])]
    found, diagnostics, issues = {}, [], {}
    with TemporaryDirectory(prefix="scanner-economics-full-") as temporary:
        temporary = Path(temporary)
        source, primary, version, settings, dependencies = compile_inputs(repo, unit, archive, targets, contexts, temporary / "project")
        for i, (keys, contracts) in enumerate(scopes):
            config = temporary / f"{i}-config.json"
            config.write_bytes(pretty(dict(production=[primary], dependencies=dependencies, contracts={primary: contracts},
                                           dependency_only_sections={primary: [dict(s, sha256=unit["sha"]) for s in sections]},
                                           remappings=settings.get("remappings", []), compiler_settings={k: settings[k] for k in
                                               ("optimizer", "viaIR", "evmVersion", "libraries") if k in settings})))
            result = temporary / f"{i}-run"
            command = [sys.executable, "-m", "scanner", "scan", str(source), "--static-only", "--detectors", ",".join(keys),
                       "--output", str(result), "--config", str(config), "--solc-js", str(modules[version])]
            process = subprocess.run(command, cwd=HOME_DIR, capture_output=True, text=True)
            assert (result / "report.json").exists(), process.stderr
            report = read(result / "report.json")
            diagnostics.extend(report["diagnostics"])
            hashes = {s["path"]: s["sha256"] for s in report["sources"]}
            for detector in keys:
                result = report["detectors"][detector]
                issues[detector] = result["issues"]
                found.update({(detector, hashes[r["path"]], r["contract"], r["entry"], r["line"]): r for r in result["items"]})
    matched = dict(found)
    declared_at = {}
    for record in records:
        key = identity(record)
        if record["detector"] == "E3" and key not in matched:
            # E3 archived the production host's file. Inherited entries can be
            # declared in an exact dependency of the same compilation.
            options = [k for k in found if k[0] == "E3" and k[2:] == key[2:]]
            if len(options) == 1:
                original = options[0]
                declared_at[key] = original[1]
                matched[key] = found[original]
    compared = [compare(frozen, matched.get(identity(frozen))) for frozen in records]
    for diff in compared:
        if sha := declared_at.get(identity(diff)):
            diff["declaring_source_sha256"] = sha
    target.write_bytes(pretty(dict(records=compared, diagnostics=diagnostics, compiler=report["compiler"],
                                   unit_sha256=unit["sha"], scopes=scopes, issues=issues)))
    changed = [dict(row=diff, actual=matched[identity(diff)]) for diff in compared if identity(diff) in matched and
               (diff.get("wire_status") == "changed" or diff.get("effects_status") == "changed")]
    (output / "differences" / target.name).write_bytes(pretty(changed))
    return compared


def count(rows):
    return {d: {f: dict(Counter(r.get(f, "not_applicable") for r in rows if r["detector"] == d))
                for f in ("candidate", "effects_status", "wire_status")} for d in ("E1", "E2", "E3")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("research_repository", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--reuse-fixtures", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--refresh-unit", type=int, action="append", default=[])
    args = parser.parse_args()
    repo = args.research_repository.resolve()
    exp = repo / "experiments"
    units = read(exp / "215-entitlement-credit/census.json")
    archive = read(exp / "192-business-config-project-ast/manifest.json")
    targets = {t["source_sha256"]: t for t in archive["targets"]}
    contexts = {e["entrypoint_sha256"]: e for e in read(exp / "11-actaint-buggy-batch/plan.complete-v2.json")["entries"] if e.get("source_dir")}
    modules = compilers(repo)
    modules["0.8.1"] = exp / "17-generic-expansion-validation/environment/solcjs-exact/0.8.1"
    groups, rows, failures = defaultdict(list), [], []
    reused = {identity(r): r for r in read(args.reuse_fixtures)["cases"]} if args.reuse_fixtures else {}
    for r in cohorts(exp, units):
        pinned = reused.get(identity(r))
        if not pinned:
            groups[r["unit"]].append(r)
            continue
        ref = r["wire_20000" if pinned["frozen_budget"] == 20_000 else "wire_4000"]
        assert ref == pinned["frozen_request_sha256"], identity(r)
        rows.append(dict(compare(r, None), candidate="matched", effects_count=pinned["effects"],
                         effects_status="byte_exact", wire_status="byte_exact", reused_fixture=True,
                         actual_wire_20000=r["wire_20000"]))
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "differences").mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = {}
        for n, records in groups.items():
            path = args.output / (units[n]["sha"] + ".json")
            if args.resume and n not in args.refresh_unit and path.is_file():
                prev = read(path)["records"]
                assert [identity(r) for r in prev] == [identity(r) for r in records], path
                rows.extend(prev)
            else:
                jobs[n] = pool.submit(scan, repo, units[n], records, args.output, modules, archive, targets, contexts)
        for n, future in jobs.items():
            try:
                rows.extend(future.result())
            except (KeyError, ValueError, OSError, AssertionError) as exc:
                failures.append(dict(unit=n, path=units[n]["path"], error=str(exc)))
                for frozen in groups[n]:
                    rows.append(dict(compare(frozen, None), candidate="unverified"))
    summary = dict(registry_version=247, model_calls=0, results=count(rows), failures=failures, entries=rows)
    (args.output / "summary.json").write_bytes(pretty(summary))
    print(json.dumps(summary["results"], ensure_ascii=False), flush=True)
    for f in failures:
        print(f, flush=True)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
