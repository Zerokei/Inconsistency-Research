"""Read the completed static stages, then compare the 203 receipts and 205 directed queue."""
from argparse import ArgumentParser
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from run import HERE, ROOT, BASE, read, verify_bytes


def identity(row):
    return row["bundle"], row["contract"], row["a"], row["b"]


def evidence(row):
    return sorted(json.dumps(e, sort_keys=True, separators=(",", ":")) for e in row["evidence"])


def fingerprint(items):
    return sha256(json.dumps(items, separators=(",", ":")).encode()).hexdigest()


def scopes(path):
    data = read(path) if path.suffix != ".gz" else json.loads(gzip.decompress(path.read_bytes()))
    return data["registry_version"], {
        c["case_id"]: [(s["path"], s["sha256"], s.get("target_scope"), s.get("source_provenance"), s.get("source_flags"))
                       for s in c["source_files"]] for c in data["cases"] if c["directory"].startswith("datasets/test_cases/")}


def compare(directory):
    seeds, pairs = [json.loads(gzip.decompress((directory / f"{stage}.json.gz").read_bytes()))
                    for stage in ("seeds", "pairs")]
    manifest = read(HERE / "manifest.json")
    for name, digest in manifest["evaluation_sha256"].items():
        verify_bytes((ROOT / name).read_bytes(), digest)
    batches = read(BASE / "manifest.json")["bundles"]
    assert list(seeds) == list(pairs) == [b["key"] for b in batches]
    locked = read(BASE / "lock.json")
    actual, counts, mismatches = {}, [], []
    seed_declarations, paired_declarations = set(), set()
    for b in batches:
        key = b["key"]
        receipt_path = f"receipts/{key}.json"
        verify_bytes((BASE / receipt_path).read_bytes(), locked[receipt_path])
        receipt = read(BASE / receipt_path)
        assert receipt["key"] == key and receipt["status"] == "ok"
        src = {u["path"]: p for u, p in zip(b["units"], b["origins"], strict=True)}
        digests = {u["path"]: u["sha256"] for u in b["units"]}
        stats = Counter()
        legacy = {stage: data[key]["legacy_retry"] for stage, data in (("seeds", seeds), ("pairs", pairs))}
        for a, p, old in zip(seeds[key]["groups"], pairs[key]["groups"], receipt["contracts"], strict=True):
            assert a["contract"] == p["contract"] == old["name"]
            assert a["location"] == p["location"] == [old["unit"], old["start"]]
            assert a["entries"] == old["entries"]
            if old["directions"] != len(p["pairs"]):
                mismatches.append([key, a["contract"], a["location"], old["directions"], len(p["pairs"])])
            eligible = {s["signature"]: s["location"] for s in a["seeds"]}
            assert len(eligible) == len(a["seeds"])
            for signature, (unit, line) in eligible.items():
                seed_declarations.add((digests[unit], line, signature))
            for d in p["pairs"]:
                unit, line = d["locations"]["a"]
                paired_declarations.add((digests[unit], line, d["a"]))
            types = Counter("both" if s["records"] and s["effects"] else "local" if s["records"] else "remote"
                            for s in a["seeds"])
            assert all(s["records"] or s["effects"] for s in a["seeds"])
            stats.update(contracts=1, entries=a["entries"], seeds=len(eligible), contracts_with_seeds=int(bool(eligible)),
                         contracts_with_pairs=int(bool(p["pairs"])), paired_a=len({d["a"] for d in p["pairs"]}),
                         directions=len(p["pairs"]), **types)
            for d in p["pairs"]:
                assert eligible[d["a"]] == d["locations"]["a"]
                row = dict(bundle=key, cases=b["cases"], contract=a["contract"], a=d["a"], b=d["b"],
                           locations={side: [src[u], line] for side, (u, line) in d["locations"].items()},
                           evidence=d["evidence"])
                k = identity(row)
                assert k not in actual
                actual[k] = row
        counts.append(dict(bundle=key, cases=b["cases"], legacy=legacy, **stats))
    old = read(HERE.parent / "205-all-pair-review/queue.json")
    old_ids = {identity(q) for q in old}
    assert len(old_ids) == len(old)
    old_taint = read(HERE.parent / "228-pair-reportability/results.json")
    assert [r["pair"] for r in old_taint] == list(range(1, len(old) + 1))
    reviews = []
    for n, (q, verdict) in enumerate(zip(old, old_taint, strict=True), 1):
        key = identity(q)
        fresh = actual.get(key)
        rev = key[:2] + (key[3], key[2])
        checks = {"same_direction": bool(fresh), "same_locations": bool(fresh and q["locations"] == fresh["locations"]),
                  "same_evidence": bool(fresh and evidence(q) == evidence(fresh)), "reverse_present": rev in actual}
        reviews.append(dict(pair=n, **{f:q[f] for f in ("bundle","cases","contract","a","b","locations")},
                            **checks, old_evidence_sha256=fingerprint(evidence(q)),
                            new_evidence_sha256=fingerprint(evidence(fresh)) if fresh else None,
                            old_predicates=sorted({e.get("predicate") or e["obligation"] for e in q["evidence"]}),
                            historical_228=verdict["reportability"], historical_status=verdict["status"]))
    extra = [row for k, row in actual.items() if k not in old_ids]
    same = not extra and not mismatches and all(all(row[f] for f in ("same_direction","same_locations","same_evidence")) for row in reviews)
    def total(rows, weighted):
        total = Counter()
        for r in rows:
            total.update({k: v * (len(r["cases"]) if weighted else 1)
                          for k, v in r.items() if isinstance(v, int)})
        return dict(total)
    return dict(summary=dict(bundles=len(batches), cases=sum(len(b["cases"]) for b in batches),
                             unique_inputs=total(counts, False), expanded_cases=total(counts, True),
                             bundles_with_seeds=sum(r["seeds"] > 0 for r in counts), bundles_with_pairs=sum(r["directions"] > 0 for r in counts),
                             distinct_seed_declarations=len(seed_declarations), distinct_paired_declarations=len(paired_declarations),
                             added=len(extra), missing=sum(not r["same_direction"] for r in reviews),
                             locations_changed=sum(r["same_direction"] and not r["same_locations"] for r in reviews),
                             evidence_changed=sum(r["same_direction"] and not r["same_evidence"] for r in reviews),
                             equivalent=same, new_model_requests=0),
                pair_audit=reviews, additional_pairs=extra, contract_volume_differences=mismatches, inputs=counts)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=HERE/"results")
    parser.add_argument("--write", action="store_true", help="Write a new comparison in the result directory")
    parser.add_argument("--check-registry", type=Path, help="Also compare test-case identities and source descriptors with a registry")
    args = parser.parse_args()
    if args.check_registry:
        old_version, old_scope = scopes(BASE/"registry.json.gz")
        current_version, current_scope = scopes(args.check_registry)
        assert old_scope == current_scope
        print(f"registry {current_version}: same {len(old_scope)} input case descriptors as registry {old_version}")
    result = compare(args.directory)
    path = args.directory/"comparison.json"
    if args.write:
        with path.open("x") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
            f.write("\n")
    else:
        assert read(path) == result
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
