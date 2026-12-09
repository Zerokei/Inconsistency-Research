"""Verify the closed regression, score reviewed changes and optionally replay every SMT check."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import subprocess

from detect import BASE, HERE, SOLVER, canonical, read, sha, source_bytes
from verify import replay


def count_entry(stats, entry):
    stats["entries"] += 1
    stats["entries_with_ir"] += "ir" in entry
    stats["entries_with_bytecode"] += bool(entry["codegen"])
    stats["risk_entries"] += any(q["verdict"] == "risk" for q in entry["claims"])
    stats["checks"] += entry["checks"]
    for q in entry["claims"]:
        stats["obligations"] += 1
        stats[q["verdict"]] += 1


def source_span(at, sources):
    name, first, last, start, end = at
    raw = source_bytes(sources[name])
    assert 0 <= start < end <= len(raw)
    assert raw[:start].count(b"\n") + 1 == first and raw[:end-1].count(b"\n") + 1 == last
    return raw[start:end].decode()


def review_change(old, q, entry, sources, review):
    pair = q["account_pair"]
    assert q["family"] == "E1" and q["kind"] == "ledger_debit" and q["at"] == pair["debit_at"]
    assert (review["host"],review["method"]) == (entry["host"],entry["signature"].split("(")[0])
    assert all(pair[k] == review[k] for k in ("source","target","index"))
    assert q["operands"]["holder"] == pair["source"] and q["operands"]["amount"] == pair["amount"]
    assert pair["frame_sender"] == "U" and entry["codegen"] and q["verdict"] == review["verdict"]
    if pair["source"] == "U":
        assert q["allowed"] == ["bool",True] and q["checks"] == ["sat","unsat"]
    else:
        assert q["allowed"] == ["=","U",pair["source"]] and q["checks"] == ["sat","sat"]
    if entry["host"] == "Pools":
        assert q["operands"]["ledger"] == "mapTokenMember_Units"
        assert dict(A0="units",A1="token",A2="member").items() <= entry["roles"].items()
        assert old["operands"]["holder"] == "A1" and old["verdict"] == "risk"
    terms = ("operands","checks","verdict","formula_sha256")
    return dict(before={k:old[k] for k in terms}, after={k:q[k] for k in terms},
                allowed=q["allowed"],pair=pair,roles=entry["roles"],
                debit_source=source_span(pair["debit_at"],sources),
                credit_source=source_span(pair["credit_at"],sources),matches=review["matches"])


def collect(corpus, reviews):
    before, after = Counter(), Counter()
    facts, changed, programs, hashes = {}, {}, [], {}
    expected = {Path(job)/f"{p['number']:02}-solve.json.gz" for job,sc in corpus.items() for p in sc["profiles"]}
    assert {p.relative_to(HERE/"runs") for p in (HERE/"runs").rglob("*-solve.json.gz")} == expected
    for job,sc in corpus.items():
        for profile in sc["profiles"]:
            number = profile["number"]
            rel = Path("runs")/job/f"{number:02}-solve.json.gz"
            build, graph = (read(BASE/rel.with_name(f"{number:02}-{stage}.json.gz")) for stage in ("compile","graph"))
            old, fresh = read(BASE/rel), read(HERE/rel)
            hashes[str(rel)] = sha((HERE/rel).read_bytes())
            assert (job,number,profile["config_sha256"],profile["compiler"]["sha256"]) == (
                fresh["job"],fresh["profile"],fresh["config_sha256"],fresh["compiler_sha256"])
            for stage, record in (("compile",build),("graph",graph)):
                assert sha(canonical({k:v for k,v in record.items() if k != "input_sha256"})) == fresh[stage+"_sha256"]
            assert old["uncompiled"] == fresh["uncompiled"] == graph["uncompiled"]
            sources = {s["path"]:s["sha256"] for s in profile["sources"]}
            for og,ng,gg in zip(old["groups"],fresh["groups"],graph["groups"],strict=True):
                assert og["ast_sha256"] == ng["ast_sha256"] == gg["ast_sha256"]
                for older,entry,identity in zip(og["entries"],ng["entries"],gg["entries"],strict=True):
                    assert all(older[k] == entry[k] == v for k,v in identity.items())
                    assert older.get("limits") == entry.get("limits")
                    count_entry(before,older)
                    count_entry(after,entry)
                    if entry["checks"]:
                        assert sha(entry["smt2"].encode()) == entry["smt_sha256"]
                        programs.append(entry)
                    entry_changed = False
                    for prev,q in zip(older["claims"],entry["claims"],strict=True):
                        assert all(prev[k] == q[k] for k in ("id","family","kind","at","frames","basis","effect_index"))
                        op = q["id"]
                        assert op not in facts
                        facts[op] = dict(id=op,job=job,profile=number,host=entry["host"],signature=entry["signature"],
                                         ir=entry["ir"],codegen=entry["codegen"],family=q["family"],at=q["at"][:3],
                                         bounded=entry.get("bounded"),source_sha256=sources[q["at"][0]])
                        fields = ("operands","formula_sha256","checks","verdict")
                        if any(prev[k] != q[k] for k in fields):
                            entry_changed = True
                            assert op in reviews, (op,job,entry["signature"])
                            changed[op] = dict(**facts[op],**review_change(prev,q,entry,sources,reviews[op]))
                        else:
                            assert op not in reviews and "account_pair" not in q, op
                        facts[op]["risk"] = q["checks"] == ["sat","sat"] and q["verdict"] == "risk"
                    if not entry_changed:
                        assert older.get("smt_sha256") == entry.get("smt_sha256")
                        assert older.get("roles") == entry.get("roles")
    assert changed.keys() == reviews.keys()
    return before,after,facts,changed,programs,hashes


def score(facts, changes):
    roots = read(BASE/"evaluation/roots.json")
    groups, matched = {}, {}
    preserved = Counter()
    for root,r in roots.items():
        refs = []
        for old in r["evidence"]:
            evidence = facts[old["id"]]
            assert evidence["risk"] and old["id"] not in changes
            assert all(evidence[k] == v for k,v in old.items())
            refs.append(evidence)
            preserved["prior_evidence_records"] += 1
        assert any(x["codegen"] for x in refs) == r["strict"] and bool(refs) == r["typed_inclusive"]
        preserved["prior_strict_roots"] += r["strict"]
        preserved["prior_typed_inclusive_roots"] += r["typed_inclusive"]
        for op,change in changes.items():
            if root in change["matches"]:
                assert facts[op]["risk"] and change["job"] in r["scenarios"]
                refs.append(facts[op])
        typed, strict = bool(refs), any(ref["codegen"] for ref in refs)
        if refs:
            matched[root] = {"strict":strict,"evidence_ids":[ref["id"] for ref in refs]}
        keys = ["all",r["fit"]]
        if r["fit"] == "direct":
            keys.extend((r["previous_family"],"previously_guided" if r["previously_guided"] else "previously_review_only"))
        for key in keys:
            g = groups.setdefault(key, dict(total=0,bytecode=0,typed_inclusive=0))
            g["total"] += 1
            g["bytecode"] += strict
            g["typed_inclusive"] += typed
    assert all(root in roots for ch in changes.values() for root in ch["matches"])
    return groups,matched,preserved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="rebuild results and receipt checksums")
    parser.add_argument("--replay", action="store_true", help="rerun all stored SMT programs")
    args = parser.parse_args()
    manifest = read(HERE/"manifest.json")
    root_dir = HERE.parents[1]
    assert sha((root_dir/manifest["cohort"]).read_bytes()) == manifest["cohort_sha256"]
    assert sha(gzip.decompress((root_dir/manifest["registry_snapshot"]).read_bytes())) == manifest["registry_sha256"]
    assert sha((BASE/"inputs.json.gz").read_bytes()) == manifest["neutral_input_sha256"]
    for name,digest in manifest["dependencies"].items():
        assert sha((root_dir/name).read_bytes()) == digest, name
    for name,digest in read(BASE/"artifact-hashes.json").items():
        assert sha((BASE/name).read_bytes()) == digest, name
    assert subprocess.check_output([SOLVER,"-version"],text=True).strip() == read(BASE/"manifest.json")["runtime"]["z3"]
    corpus = read(BASE/"inputs.json.gz")
    before,after,facts,changed,programs,hashes = collect(corpus,read(HERE/"review.json"))
    groups,matched,preserved = score(facts,changed)
    parent = read(BASE/"results.json")
    assert all(before[k] == parent["counts"][k] for k in ("entries","entries_with_bytecode","risk_entries"))
    assert before["checks"] == parent["counts"]["distinct_checks_within_entries"]
    assert all(before[k] == n for k,n in parent["obligations"].items())
    controls = read(HERE/"legal-operations.json.gz")
    assert controls == read(BASE/"controls/legal-operations.json.gz")
    extra = []
    for c in controls.values():
        for r in c["records"]:
            if "smt2" in r:
                extra.append(dict(smt2=r["smt2"],smt_sha256=r["smt_sha256"],checks=r["smt2"].count("(check-sat)"),
                                  claims=[dict(id=q[0],checks=q[1],check_indices=i)
                                          for q,i in zip(r["checks"],r["check_indices"],strict=True)]))
    if args.replay:
        with ThreadPoolExecutor(6) as pool:
            assert sum(pool.map(replay,programs)) == after["checks"]
            supplementary = sum(pool.map(replay,extra))
        print(f"Replayed {after['checks']} project and {supplementary} branch-control checks.")
    scores = dict(registry_version=manifest["registry_version"],revision=manifest["cohort_revision"],
                  scenarios=len(corpus),profiles=len(hashes),before=before,after=after,baseline_groups=parent["groups"],
                  groups=groups,preserved=preserved,matched_roots=matched,changed_claims=changed,
                  legal_controls={name:c["result"] for name,c in controls.items()})
    hashes["legal-operations.json.gz"] = sha((HERE/"legal-operations.json.gz").read_bytes())
    for name,data in (("results.json",scores),("receipt-hashes.json",hashes)):
        if args.write:
            (HERE/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
        else:
            assert read(HERE/name) == data, name
    if not args.write:
        for name,digest in read(HERE/"checkpoint.json")["sha256"].items():
            assert sha((HERE/name).read_bytes()) == digest, name
    print(f"{len(corpus)} scenarios, {len(hashes)-1} profiles, {after['entries']} entries, {after['obligations']} obligations, "
          f"{len(changed)} reviewed changes. Strict {groups['all']['bytecode']}/{groups['all']['total']}.")


if __name__ == "__main__":
    main()
