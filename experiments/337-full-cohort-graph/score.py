"""Project real CLI decisions onto the frozen paper GT after detection."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import argparse
import gzip
import json
import sys

from scan import BUILD, EX, HERE, PREVIOUS, ROOT, archive_key, canonical, implementation, profile_table, read, sha

sys.path.insert(0, str(EX / "325-direct-root-baseline"))
from baseline import normalized

EVAL = BUILD / "evaluation"


def snapshot(folder):
    added = {}
    for path in sorted(folder.glob("*/report.json")):
        report = read(path)
        assert report["run_config"]["mode"] == "offline" and not report["fixture_sha256"]
        assert report["run_config"]["detectors"] == read(HERE / "manifest.json")["detectors"]
        added[path.parent.name] = dict(sources=report["sources"], compiler=report["compiler"],
            implementation=report["implementation_sha256"], config=report["config_sha256"],
            run_config=report["run_config"], diagnostics=report["diagnostics"], compiled=report["compiled"],
            stages={k:dict(status=v["status"], issues=v["issues"]) for k,v in report["detectors"].items()},
            **read(path.with_name("authorization-graphs.json")))
    return added


def entry_key(e):
    return e["host_file"], e["host"], e["file"], e["signature"], e["line"]


def validate_profile(run, profile, manifest):
    assert run["implementation"] == manifest["implementation_sha256"]
    assert run["compiler"] == profile["compiler"]["version"]
    assert sha(ROOT / profile["compiler"]["path"]) == profile["compiler"]["sha256"]
    fields = ("path", "role", "sha256")
    assert sorted(tuple(s[k] for k in fields) for s in run["sources"]) == sorted(
        tuple(s[k] for k in fields) for s in profile["sources"])
    settings = dict(profile["settings"])
    remappings = settings.pop("remappings", [])
    conf = dict(compiler_settings=settings, remappings=remappings,
                dependency_only_sections=profile["sections"])
    for name, role in (("production","production"),("dependencies","dependency")):
        conf[name] = [s["path"] for s in profile["sources"] if s["role"] == role]
    from scanner.source import digest
    assert digest(canonical(conf)) == run["config"], profile["scope_sha256"]


@lru_cache
def original(job, number):
    build = read(BUILD / "runs" / job / f"{number:02d}-compile.json.gz")
    graph = read(BUILD / "runs" / job / f"{number:02d}-graph.json.gz")
    owners = {entry_key(e):e["owner"] for g in graph["groups"] for e in g["entries"]}
    bytecode = {(o["file"], o["name"]) for g in build["groups"] for o in g["objects"]
                if o["object_length"] > 0 and o["object_sha256"]}
    return owners, bytecode


def matches(e, owner, ref):
    for t in ref["entries"]:
        fn = t["function"]
        if t["contract"] in (e["host"], owner) and (
            normalized(fn) == normalized(e["signature"]) if "(" in fn else fn == e["signature"].split("(")[0]):
            return True
    return False


def join(added):
    table = profile_table()
    manifest = read(HERE / "manifest.json")
    assert implementation() == manifest["implementation_sha256"]
    archive = read(PREVIOUS / "runs.json.gz")
    runs = {}
    used, fresh = set(), set()
    for (job,i), profile in table.items():
        key = archive_key(job,i,archive)
        if key in archive:
            run = archive[key]
            used.add(key)
        else:
            run = added[key]
            fresh.add(key)
        validate_profile(run,profile,manifest)
        runs[job,i] = run
    assert used == archive.keys() - {"signed-control", "with-observer"}
    assert fresh == added.keys() and len(fresh) == manifest["new_profiles"]
    return runs


@lru_cache
def declarations(digest, path):
    from scanner.forward.solidity import parse
    if path:
        raw = (ROOT / path).read_bytes()
    else:
        packed = EX / "303-scanner-037-full-rescan/sources" / digest[:2] / (digest + ".gz")
        raw = gzip.decompress(packed.read_bytes())
    import hashlib
    assert hashlib.sha256(raw).hexdigest() == digest
    return [(contract["name"], fn["name"], fn["start_line"], fn["end_line"])
            for contract in parse(raw.decode())["contracts"] for fn in contract["functions"] if fn["has_body"]]


def proof_sites(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from proof_sites(item)
    elif isinstance(value, list):
        if len(value) >= 3 and isinstance(value[0],str) and type(value[1]) is int and type(value[2]) is int:
            yield value[0], value[1], value[2]
        else:
            for item in value:
                yield from proof_sites(item)


def source_links(run, profile):
    # Evaluation-only, deliberately broad. A shared routine or same-name overload can
    # nominate a result for review, but is never sufficient evidence of a hit.
    files = {s["path"]:s for s in profile["sources"]}
    linked = {}
    for row in run["entries"]:
        for n, d in enumerate(row["decisions"]):
            if not d["feasible"] or not any(d["risk"]):
                continue
            names = set()
            for field in ("site", "semantic_evidence", "redemption_evidence"):
                for file, first, last in proof_sites(d.get(field)):
                    if file in files:
                        unit = files[file]
                        names.update((contract,fn) for contract,fn,lo,hi in declarations(unit["sha256"],unit.get("source_path"))
                                     if lo <= first <= last <= hi)
            linked[entry_key(row["entry"]), n] = names
    return linked


@lru_cache(maxsize=4096)
def solve_graph(wire):
    from scanner.authorization.rule import classify
    return classify(json.loads(wire))


def candidates(runs):
    roots = read(EVAL / "roots.json")
    refs = {r["root"]:r for f in EVAL.glob("*-reference.json") for r in read(f)}
    previous = {key: rows for path in EVAL.glob("*-actual.json.gz") for key, rows in read(path).items()}
    table = profile_table()
    cross = {k:source_links(r,table[k]) for k,r in runs.items()}
    store = {}
    for key, root in roots.items():
        if root["fit"] == "direct":
            continue
        indirect = {(x["job"], x["profile"], entry_key(x)) for x in previous[key]["entries"] if not x["direct"]}
        target_names = {(t["contract"], t["function"].split("(")[0]) for t in refs[key]["entries"]}
        output = []
        for (job,i), run in runs.items():
            if job not in root["scenarios"]:
                continue
            owners, bytecode = original(job,i)
            for row in run["entries"]:
                e = row["entry"]
                direct = matches(e, owners.get(entry_key(e)), refs[key])
                from_call = (job,i,entry_key(e)) in indirect
                cross_ids = {n for n in range(len(row["decisions"])) if target_names & cross[job,i].get((entry_key(e),n),set())}
                if not (direct or from_call or cross_ids):
                    continue
                risks = []
                for n,d in enumerate(row["decisions"]):
                    if not (direct or from_call or n in cross_ids):
                        continue
                    answer = solve_graph(canonical(d["graph"]))
                    assert answer == {"feasible":d["feasible"], "risk":d["risk"]}
                    if answer["feasible"] and any(answer["risk"]):
                        risks.append(dict(index=n, kind=d["kind"], site=d["site"], operands=d["operands"]))
                output.append(dict(job=job, profile=i, entry=e, direct=direct, prior_call=from_call, linked_sites=sorted(cross_ids),
                    bytecode=(e["host_file"],e["host"]) in bytecode,
                    decisions=len(row["decisions"]), risks=risks))
        store[key] = output
    return store


def score(runs):
    manifest = read(HERE / "manifest.json")
    selector = read(ROOT / "datasets/cohorts/current.json")
    assert selector["cohort"] == manifest["cohort"]
    assert sha(ROOT / selector["cohort"]) == selector["cohort_sha256"] == manifest["cohort_sha256"]
    cohort = read(ROOT / selector["cohort"])
    cases = read(EVAL / "roots.json")
    assert cases.keys() == cohort["included"].keys()
    for key, row in cohort["included"].items():
        assert sorted(row["findings"]) == sorted(cases[key]["findings"])
    previous = read(PREVIOUS / "results.json")
    assert previous["implementation"] == manifest["implementation_sha256"]
    assert previous["scoring_revision"] == 2
    retained = previous["root_status"]
    assert retained.keys() == {key for key, item in cases.items() if item["fit"] == "direct"}
    observed = candidates(runs)
    review = read(HERE / "review.json")
    assert review.keys() == {k for k,rows in observed.items() if any(e["risks"] for e in rows)}
    roots = {}
    groups = {}
    for key, case in cases.items():
        row = {k:case[k] for k in ("project","findings","fit","scenarios")}
        if key in retained:
            row.update(status=retained[key], adjudication="336 revision 2")
        else:
            entries = observed[key]
            rationale = review.get(key, {})
            hits = rationale.get("matches", [])
            for witness in hits:
                assert any(r["bytecode"] and r["job"] == witness["job"] and r["profile"] == witness["profile"]
                           and r["entry"] == witness["entry"] and any(d["index"] == witness["index"] for d in r["risks"])
                           for r in entries)
            if hits:
                stage = "matched"
            elif key in review:
                stage = "different_root"
            elif entries:
                stage = "no_risk"
            else:
                stage = "no_related_entry"
            row.update(status="source_bytecode" if hits else "no_matching_witness", adjudication=stage,
                       entries=entries, matches=hits)
            if rationale:
                row["reason"] = rationale["reason"]
        roots[key] = row
        group = groups.setdefault(row["fit"], {"total":0, "matched":0})
        group["total"] += 1
        group["matched"] += row["status"] == "source_bytecode"

    origins = {}
    for r in roots.values():
        prefixes = {job.split("-",1)[0] for job in r["scenarios"]}
        assert prefixes in ({"deployment"}, {"formal"})
        origin = "historical_deployment" if prefixes == {"deployment"} else "code4rena"
        group = origins.setdefault(origin, {"total":0, "matched":0})
        group["total"] += 1
        group["matched"] += r["status"] == "source_bytecode"

    requests = {}
    decisions = Counter()
    stages = {}
    empty = []
    for (job,i), run in runs.items():
        if not run["entries"]:
            empty.append([job,i])
        for family, stage in run["stages"].items():
            stages.setdefault(family,Counter())[stage["status"]] += 1
        for request in run["semantic_requests"]:
            key = request["request_sha256"]
            assert requests.setdefault(key,request["status"]) == request["status"]
        for e in run["entries"]:
            decisions["entries"] += 1
            decisions["decisions"] += len(e["decisions"])
            decisions["feasible_risky"] += sum(d["feasible"] and any(d["risk"]) for d in e["decisions"])
    return dict(registry_version=cohort["registry_version"], revision=cohort["cohort_revision"],
        cases=cohort["counts"]["included_cases"], findings=cohort["counts"]["included_findings"],
        profiles=len(runs), scenarios=len({job for job,i in runs}), empty_profiles=empty,
        with_any_host_bytecode=sum(bool(original(j,i)[1]) for j,i in runs),
        groups=groups, origins=origins, total=len(roots), matched=sum(g["matched"] for g in groups.values()),
        outside_panel=Counter(roots[k]["adjudication"] for k in observed), stages=stages,
        decisions=decisions, unique_semantic_requests=Counter(requests.values()), roots=roots)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--freeze", type=Path, help="rebuild from a completed scan.py output directory")
    args = ap.parse_args()
    if args.freeze:
        added = snapshot(args.freeze)
        result = score(join(added))
        (HERE / "runs-new.json.gz").write_bytes(gzip.compress(canonical(added),mtime=0))
        (HERE / "results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    else:
        manifest = read(HERE / "manifest.json")
        for filename, expected in manifest["sha256"].items():
            assert sha(ROOT / filename) == expected, filename
        result = score(join(read(HERE / "runs-new.json.gz")))
        assert result == read(HERE / "results.json")
    print(result["matched"], "/", result["total"], result["groups"], result["outside_panel"])
