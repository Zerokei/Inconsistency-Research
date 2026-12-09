"""Compare E3's project compilation and typed excerpts with the archived selector."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
from tempfile import TemporaryDirectory

from economics import digest, pretty
from frozen import HOME_DIR, compilers, read


def archive_project(repo, temp, archive, target):
    path = repo / "datasets/test_cases" / target["case_id"] / target["archive"]
    raw = path.read_bytes()
    assert digest(raw) == target["archive_sha256"], path
    data = json.loads(raw)
    standard = data.get("stdJsonInput", data)
    for name, entry in standard["sources"].items():
        relative = PurePosixPath(name)
        assert not relative.is_absolute() and ".." not in relative.parts, name
        file = temp / name
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_bytes(entry["content"].encode())
    return temp, target["source_unit"], archive["compiler"], standard.get("settings", {}), standard["sources"]


def captured_project(exp, context):
    source = exp / "11-actaint-buggy-batch" / context["source_dir"]
    candidates = [p.relative_to(source).as_posix() for p in source.rglob("*.sol")]
    settings = dict(context.get("compiler_settings") or {}, remappings=context.get("remappings", []))
    return source, context["entrypoint"], context["compiler_version"], settings, candidates


def anchored_effects(effects, fragments):
    return [dict(effect, document=fragments[effect["document"]]) for effect in effects]


def entry(row, declaration):
    return row["host"], row[declaration], row["line"]


def verify(repo, unit, expected, archive, target, context, modules):
    exp = repo / "experiments"
    sha = unit["sha"]
    with TemporaryDirectory(prefix="scanner-economic-context-") as tmp:
        tmp = Path(tmp)
        if target:
            src, primary, compiler, settings, candidates = archive_project(repo, tmp / "project", archive, target)
        else:
            src, primary, compiler, settings, candidates = captured_project(exp, context)
        assert digest((src / primary).read_bytes()) == sha, primary
        required = set(unit["compilation_sources"])
        sources = {path: digest((src / path).read_bytes()) for path in candidates}
        files = {path: h for path, h in sources.items() if h in required}
        assert set(files.values()) == required, primary
        sections = (unit.get("target_scope") or {}).get("dependency_only_sections", [])
        config, output = tmp / "config.json", tmp / "run"
        config.write_bytes(pretty(dict(production=[primary], dependencies=sorted(set(files) - {primary}),
                                       contracts={primary: unit["production"]}, remappings=settings.get("remappings", []),
                                       dependency_only_sections={primary: [dict(s, sha256=sha) for s in sections]},
                                       compiler_settings={k: settings[k] for k in ("optimizer", "viaIR", "evmVersion", "libraries") if k in settings})))
        command = [sys.executable, "-m", "scanner", "scan", str(src), "--static-only", "--detectors", "E3",
                   "--output", str(output), "--config", str(config), "--solc-js", str(modules[compiler.split("+")[0]])]
        local = subprocess.run(command, cwd=HOME_DIR, capture_output=True, text=True)
        assert (output / "report.json").is_file(), local.stderr
        report = read(output / "report.json")
        observed = report["detectors"]["E3"]
        assert not report["diagnostics"] and not observed["issues"], primary
        by_entry = {(r["contract"], r["entry"], r["line"]): r["evidence"] for r in observed["items"]}
        replay = subprocess.run(["node", str(exp / "247-economic-credit-targets/detector.cjs")], cwd=repo,
                                input=pretty(dict(units=[unit], contexts=True)), capture_output=True, check=True)
        frozen, = json.loads(replay.stdout)
        originals = {entry(row, "signature"): row for row in frozen["candidates"]}
        same_hash = 0
        for record in expected:
            name = entry(record, "entry")
            baseline, actual = originals[name], by_entry[name]
            original_hash = record["new"]["effects_sha256"]
            assert digest(pretty(baseline["effects"])) == original_hash, name
            assert anchored_effects(actual["effects"], actual["fragments"]) == anchored_effects(baseline["effects"], frozen["fragments"]), name
            assert sorted(actual["fragments"].values(), key=pretty) == sorted(
                (frozen["fragments"][key] for key in dict.fromkeys(baseline["docs"])), key=pretty), name
            same_hash += digest(pretty(actual["effects"])) == original_hash
        return dict(source=unit["path"], source_sha256=sha, compiler=report["compiler"], candidates=len(expected),
                    matched_typed_effects_and_fragments=len(expected), exact_effects_sha256=same_hash)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("research_repository", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo = args.research_repository.resolve()
    exp = repo / "experiments"
    units = {u["sha"]: u for u in read(exp / "215-entitlement-credit/census.json")}
    archive = read(exp / "192-business-config-project-ast/manifest.json")
    targets = {t["source_sha256"]: t for t in archive["targets"]}
    prior = read(exp / "11-actaint-buggy-batch/plan.complete-v2.json")
    contexts = {e["entrypoint_sha256"]: e for e in prior["entries"] if e.get("source_dir")}
    modules = compilers(repo)
    groups = defaultdict(list)
    for row in read(exp / "248-economic-credit-corpus/comparison.json")["entries"]:
        sha = row["source"]
        if row.get("new") and len(units[sha]["compilation_sources"]) > 1:
            groups[sha].append(row)
    with ThreadPoolExecutor(max_workers=3) as pool:
        runs = [pool.submit(verify, repo, units[sha], rows, archive, targets.get(sha), contexts.get(sha), modules)
                for sha, rows in groups.items()]
        verified = [result.result() for result in runs]
    args.output.write_bytes(pretty(dict(registry_version=247, model_calls=0, sources=verified)))
    print(f"Verified {sum(r['candidates'] for r in verified)} E3 project candidates across {len(verified)} sources.")


if __name__ == "__main__":
    main()
