"""Check archived pairs and their frame projections. --freeze reads fresh CLI output."""
import argparse
import gzip
import json
from pathlib import Path
import zipfile

from frames import frame_links
from controls import controls
from run import BASE, EX, HERE, PREVIOUS, ROOT, digest, inventory, read
from scanner.source import canonical

BUILD = EX / "313-role-graph-project-solve"


def unpack(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def pack(folder):
    packed = {}
    for source in sorted(folder.iterdir()):
        if not source.is_dir():
            continue
        pair = dict(state=read(source / "state.json"), runs={})
        for mode in ("source", "scenario"):
            loc = source / mode
            r = read(loc / "report.json")
            raw = (loc / "authorization-graphs.json").read_bytes()
            pair["runs"][mode] = dict(graph_sha256=digest(raw), graphs=json.loads(raw),
                                      report={k:r[k] for k in ("implementation_sha256", "config_sha256", "sources",
                                             "compiled", "compiler", "diagnostics", "run_config")},
                                      state=r.get("instance_state"),
                                      issues={k:v["issues"] for k,v in r["detectors"].items()})
        packed[source.name] = pair
    return packed


def measure(pairs):
    matrix = inventory()
    previous = unpack(PREVIOUS / "runs.json.gz")
    reference = {r["root"]: r for r in read(BASE / "results.json")["roots"]}
    cohort = read(ROOT / "datasets/cohorts/overgrant-r412-v2.json")
    profiles = unpack(BUILD / "inputs.json.gz")
    results = {}
    assert len(matrix) == 9 and len(pairs) == 3
    for key, selected in matrix.items():
        assert set(selected["findings"]) == set(cohort["included"][key]["findings"])
        if not selected["fixtures"]:
            continue
        job, = selected["scenarios"]
        fixture, = selected["fixtures"]
        spec = read(ROOT / fixture)
        p = pairs[job]
        a, b = (p["runs"][m] for m in ("source", "scenario"))
        ar, br = a["report"], b["report"]
        prior = previous[job] if job in previous else previous[job + "--1"]
        assert ar["implementation_sha256"] == br["implementation_sha256"] == prior["implementation"]
        assert ar["sources"] == br["sources"] == prior["sources"]
        assert ar["compiler"] == br["compiler"] == prior["compiler"]
        assert ar["config_sha256"] == br["config_sha256"] and ar["compiled"] == br["compiled"]
        assert ar["diagnostics"] == br["diagnostics"] and a["issues"] == b["issues"]
        assert a["state"] is None and b["state"]["sha256"] == digest(canonical(spec))
        assert ar["run_config"]["mode"] == br["run_config"]["mode"] == "offline"
        config_fields = ar["run_config"].keys() | br["run_config"].keys()
        assert {k for k in config_fields if ar["run_config"].get(k) != br["run_config"].get(k)} == {"instance_state_sha256"}
        assert a["graphs"] == b["graphs"] == {k:prior[k] for k in ("entries", "semantic_requests")}
        assert a["graph_sha256"] == b["graph_sha256"] == digest(canonical(a["graphs"]))
        state = p["state"]["bindings"]
        assert state["evidence"] == b["state"]["evidence"] and state["scenario"] == b["state"]["scenario"]
        for fact in spec["facts"]:
            matches = [x for x in state["reads"] if all(x[k] == fact[k] for k in
                       ("kind", "instance", "member", "target", "evidence"))
                       and x.get("arguments") == fact.get("arguments") and x["status"] == "known"]
            assert len(matches) == 1
        assert all(c["result"]["status"] == "unknown" and c["result"]["reason"] == "no_fact_at_phase"
                   for c in p["state"]["controls"])
        graph_rows = a["graphs"]["entries"]
        target_ids = [x["entry"] for x in reference[key]["entries"] if x["job"] == job and x["profile"] == 1]
        matched = [r for r in graph_rows if r["entry"] in target_ids]
        assert len(matched) == len(target_ids) == 1
        hashes = {s["path"]:s["sha256"] for s in ar["sources"]}
        profile, = [pf for pf in profiles[job]["profiles"] if pf["number"] == 1]
        assert hashes == {s["path"]:s["sha256"] for s in profile["sources"]}
        entries = []
        receipt = unpack(BUILD / "runs" / job / "01-graph.json.gz")
        with zipfile.ZipFile(EX / "315-role-graph-regression/ir.zip") as archive:
            for group in receipt["groups"]:
                for entry in group["entries"]:
                    raw = archive.read(entry["ir"]) if entry.get("ir") else None
                    if raw:
                        assert digest(raw) == entry["ir"]
                    entries.append((entry, group["state"], json.loads(raw) if raw else None))
        links = frame_links(entries, state, hashes)
        assert frame_links(entries, {**state, "reads":[]}, hashes) == []
        assert frame_links(entries, state, {}) == []
        all_decisions = [d for row in graph_rows for d in row["decisions"]]
        relevant = matched[0]["decisions"]
        results[key] = dict(job=job, sources=len(hashes), entries=len(graph_rows), decisions=len(all_decisions),
                            target=matched[0]["entry"], target_decisions=len(relevant),
                            target_risks=sum(d["risk"][0] for d in relevant),
                            graph_sha256=a["graph_sha256"], registered_facts=len(state["reads"]),
                            controls=p["state"]["controls"], links=links)
    # Evaluation below this point uses fixed source landmarks; the projection above has no target selectors.
    vader = results["vader-h14/AC-LP-COLLATERAL-CONSENT-01"]
    roles = {}
    selected = [l for l in vader["links"] if l["site"][:2] == ["vader-protocol/contracts/Router.sol", 390]
                and l["method"] == "lockUnits(uint256,address,address)"]
    leaves = [r for r in pairs[vader["job"]]["runs"]["source"]["graphs"]["entries"]
              if r["entry"]["host"] == "Pools" and r["entry"]["signature"] == "lockUnits(uint256,address,address)"]
    leaf, = leaves
    debit, = [d for d in leaf["decisions"] if d["site"][:2] == ["vader-protocol/contracts/Pools.sol", 180]
              and d["kind"] == "debit"]
    assert debit["operands"]["object"] == "A2" and debit["risk"] == [True]
    for link in selected:
        assert link["caller"] == "self" and link["target"] == "pools" and link["entry_exit"] is not None
        roles[link["entry"]] = link["arguments"][2]
    assert roles["borrow(uint256,address,address)"] == "caller"
    assert roles["borrowForMember(address,uint256,address,address)"] == "argument[0]"
    return dict(registry_version=412, revision=2, roots=matrix, measurements=results,
                outer_roles_at_debit=roles, controls=controls(), coverage=read(PREVIOUS / "results.json")["statuses"])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--freeze", type=Path, help="rebuild archive and results from six raw CLI reports")
    folder = p.parse_args().freeze
    if folder:
        pairs = pack(folder)
    else:
        for path, fingerprint in read(HERE / "manifest.json")["sha256"].items():
            assert digest((ROOT / path).read_bytes()) == fingerprint, path
        pairs = unpack(HERE / "pairs.json.gz")
    result = measure(pairs)
    if folder:
        (HERE / "pairs.json.gz").write_bytes(gzip.compress(canonical(pairs), mtime=0))
        (HERE / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    else:
        assert result == read(HERE / "results.json")
    print([(k, v["entries"], v["decisions"], len(v["links"])) for k,v in result["measurements"].items()])
    print(result["outer_roles_at_debit"])


if __name__ == "__main__":
    main()
