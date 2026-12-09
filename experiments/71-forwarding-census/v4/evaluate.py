"""Post-census verification of file coordinates, canonical input, legacy witnesses and 081."""

import argparse
from collections import defaultdict
import gzip
from importlib import import_module
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
run = import_module("experiments.71-forwarding-census.v4.run")
# Projection independently computed from the hash-checked 6.8 MB v3 primary archive.
V3_WITNESS_HASH = "5e1209e928d68b684cce6a2107ebf6082254162cba0e219a7316afcddde5e3fb"


def read(path):
    return json.loads(path.read_bytes())


def verify_scope(scope):
    frozen = read(run.BASE.parent / "70-delegated-payer-census/manifest.json")
    old_meta = run.census._source_metadata(frozen)
    new_registry = json.loads(gzip.decompress((HERE / "registry-204.json.gz").read_bytes()))
    new_meta = {s["path"]: s for c in new_registry["cases"] for s in c.get("source_files", [])}
    units = {(u["project"], u["sha"]): u for u in scope["units"] if not u["added"]}
    expected = {}
    for u in frozen["sources"]:
        if not u["runtime_active"]:
            continue
        paths = [p for p in u["paths"] if not run.census._is_test_path(p) and not any(
            m.get("source_provenance") in run.census.NON_SOURCE_PROVENANCE
            or set(m.get("source_flags", [])) & run.census.NON_SOURCE_FLAGS for m in old_meta[p])]
        if paths:
            expected[u["project"], u["sha"]] = (paths, u["dependency_only"])
    assert expected == {key: (u["paths"], u["dependency_only"]) for key, u in units.items()}
    added = {p for u in scope["units"] if u["added"] for p in u["paths"]}
    assert set(new_meta) - set(old_meta) == added and not set(old_meta) - set(new_meta)
    for u in scope["units"]:
        for path in u["paths"]:
            assert new_meta[path]["sha256"] == u["sha"]
            assert Path(path).parts[2] in u["cases"]
            if path in old_meta:
                assert all(m.get("target_scope") == new_meta[path].get("target_scope") for m in old_meta[path])
    return {"original_eligible_project_source_units": len(units), "added_paths": sorted(added)}


def verify_frames(rows, sources):
    count = 0
    sites = set()
    checked = set()
    for row in rows:
        entry, w = row["entry"], row["witness"]
        assert row["id"] == run.digest(run.encoded({"entry": entry, "witness": w}))
        frames = w["call_path"]
        assert len(frames) <= run.v3.MAX_HOPS + 1
        assert all(frames[0][k] == entry[k] for k in ("declaration", "source_sha256"))
        assert frames[0]["function"] == entry["signature"]
        assert all(w["call"][k] == v for k, v in frames[-1].items())
        for i, frame in enumerate(frames):
            count += 1
            last = i == len(frames) - 1
            method = "call" if last else frames[i+1]["function"].split("(")[0]
            loc = (frame["source_sha256"], frame["start_offset"], frame["line"], method)
            if loc not in sites:
                sha, offset, line, name = loc
                text = sources[sha]
                assert re.match(re.escape(name) + r"\b", text[offset:])
                assert text.count("\n", 0, offset) + 1 == line
                sites.add(loc)
            if frame.get("dispatch"):
                edge = frame["dispatch"]
                assert edge["implementation_source"] == frames[i+1]["source_sha256"]
                assert edge["implementation_declaration"] == frames[i+1]["declaration"]
                assert edge["binding"] in {"conditional_abi_match", "explicit_new"}
                for sha, line in [(edge["interface_source"], edge["interface_line"]),
                                  (edge["implementation_source"], edge["implementation_line"])]:
                    if (sha, line, method) not in checked:
                        assert re.search(r"\bfunction\s+" + re.escape(method) + r"\b",
                                         "\n".join(sources[sha].splitlines()[line-1:line+2]))
                        checked.add((sha, line, method))
            elif not last:
                assert frame["source_sha256"] == frames[i+1]["source_sha256"]
    return {"checked_frames": count, "distinct_call_sites": len(sites), "abi_declarations_checked": len(checked)}


def score_old(rows):
    oracle = read(run.BASE / "oracle.json")
    legacy = sorted(r["id"] for r in rows if "v3_original" in r["policies"])
    assert len(legacy) == 80 and run.digest(run.encoded(legacy)) == V3_WITNESS_HASH
    assert all("v4_context" in r["policies"] for r in rows if r["id"] in legacy)
    matches = {}
    for item in oracle["direct_gt"]:
        src = item["entry"]["source"]
        branch = item["business_branch_anchor"]
        branch_sha = run.digest((ROOT / branch["path"]).read_bytes())
        terminal = item["witness"]["call_source"]
        term_sha = run.digest((ROOT / terminal["path"]).read_bytes())
        found = []
        for r in rows:
            e, w = r["entry"], r["witness"]
            if ("v4_context" in r["policies"] and e["source_sha256"] == src["sha256"]
                    and e["declaration"] == item["entry"]["declaration"] and e["signature"] == item["entry"]["signature"]
                    and e["start_line"] == src["definition_line"] and e["end_line"] == src["end_line"]
                    and w["call"]["source_sha256"] == term_sha and w["call"]["line"] == terminal["line"]
                    and any(p["index"] == item["selector_parameter_index"] for p in w["selector"]["source_parameters"])
                    and any((f["source_sha256"], f["line"]) == (branch_sha, branch["line"]) for f in w["call_path"])):
                found.append(r["id"])
        assert found, item["id"]
        matches[item["id"]] = found
    return {"preserved_v3_witnesses": len(legacy), "v3_witness_digest": V3_WITNESS_HASH,
            "original_registered_business_branches": matches}


def score_081(rows, scope):
    old_path = "datasets/test_cases/decent-utb-m3/buggy/UTB.sol"
    new_path = "datasets/test_cases/decent-utb-m3/buggy/src/UTBExecutor.sol"
    lookup = {p: u["sha"] for u in scope["units"] for p in u["paths"]}
    before, after = lookup[old_path], lookup[new_path]
    result = []
    for row in rows:
        e, w = row["entry"], row["witness"]
        if not ("v4_context" in row["policies"] and e["source_sha256"] == before
                and e["start_line"] == 534 and e["signature"].startswith("receiveFromBridge(")):
            continue
        frames = w["call_path"]
        assert [f["source_sha256"] for f in frames] == [before, before, after, after]
        assert [f["function"].split("(")[0] for f in frames] == ["receiveFromBridge", "_swapAndExecute", "execute", "execute"]
        assert [f["declaration"] for f in frames] == ["UTB", "UTB", "UTBExecutor", "UTBExecutor"]
        edge = frames[1]["dispatch"]
        assert (edge["receiver"], edge["binding"], edge["implementation_line"], edge["abi_signature"]) == (
            "executor", "conditional_abi_match", 19, "execute(address,address,bytes,address,uint256,address)")
        assert edge["argument_expressions"] == ["target", "paymentOperator", "payload", "tokenOut", "amountOut", "refund"]
        assert w["target_sources"] == [{"index": 1, "name": "target", "path": ""}]
        assert w["selector"]["source_parameters"] == [{"index": 3, "name": "payload", "path": ""}]
        lines = [f["line"] for f in frames]
        entry_call, interface_call, overload_call, final_call = lines
        assert entry_call == 541 and interface_call in (366, 376) and overload_call == 28 and final_call in (52, 65, 70)
        if (interface_call, final_call) in {(366, 52), (376, 70)}:
            status = "source_consistent_if_configured"
            reason = ("Both guards select native token." if interface_call == 366
                      else "Both guards select ERC-20 and extraNative is zero.")
        else:
            status = "incompatible_branch_guards"
            reason = ("The six-argument overload passes zero for extraNative." if final_call == 65
                      else "The outer and inner branches require opposite values of tokenOut == address(0).")
        result.append({"witness_id": row["id"], "lines": lines, "binding": edge["binding"], "branch_review": status,
                       "reason": reason})
    assert {tuple(r["lines"]) for r in result if r["branch_review"] == "source_consistent_if_configured"} == {
        (541, 366, 28, 52), (541, 376, 28, 70)}
    assert not any("v3_original" in r["policies"] and r["entry"]["source_sha256"] == before for r in rows)
    return {"case": "081 / Decent UTB M-03", "entry_source": old_path, "implementation_source": new_path,
            "entry_parameter_for_target": "target", "entry_parameter_for_selector": "payload",
            "deployment_preconditions": ["UTB.executor refers to this implementation",
                                         "the executor's onlyOwner guard accepts UTB"],
            "paths": sorted(result, key=lambda r: r["lines"])}


def calculate(directory):
    if not __debug__:
        raise RuntimeError("run evaluation with Python assertions enabled")
    scope = read(HERE / "scope.json")
    src = {u["sha"]: (ROOT / u["paths"][0]).read_bytes().decode() for u in scope["units"]}
    rows = json.loads(gzip.decompress((directory / "paths.json.gz").read_bytes()))
    stats = read(directory / "results.json")
    normal = stats["profiles"]["v3_original"]
    main = stats["profiles"]["v4_context"]
    changes = {p: {"before": before["candidates"], "after": main["projects"][p]["candidates"],
                   "paths_before": before["paths"], "paths_after": main["projects"][p]["paths"]}
               for p, before in normal["projects"].items() if before != main["projects"][p]}
    for policy, profile in stats["profiles"].items():
        selected = [r for r in rows if policy in r["policies"]]
        seen = defaultdict(set)
        for r in selected:
            seen[r["entry"]["project"]].add(r["entry"]["candidate_key"])
        assert len(selected) == profile["paths"]
        assert all(sorted(seen[p]) == info["candidate_keys"] for p, info in profile["projects"].items())
    return {"scope": verify_scope(scope), "coordinates": verify_frames(rows, src),
            "baseline": score_old(rows), "case_081": score_081(rows, scope), "project_changes": changes}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=HERE)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    value = calculate(args.directory)
    out = run.census.encode(value).encode()
    path = args.directory / "evaluation.json"
    if args.check:
        if path.read_bytes() != out:
            raise ValueError("evaluation changed")
    else:
        path.write_bytes(out)
    print("Verified original witnesses, source coordinates, case 081 and per-project counts.")
