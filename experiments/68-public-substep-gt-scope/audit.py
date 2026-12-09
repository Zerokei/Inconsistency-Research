"""Retrospective join of registered findings to experiment 67. No new findings are generated."""

import argparse
import gzip
import hashlib
import json
import sys
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREV = HERE.parent / "67-public-substep-frequency"
sys.path.insert(0, str(PREV))
from census import edges_for, reachable


def read(p):
    return json.loads(p.read_bytes())


def digest(b):
    return hashlib.sha256(b).hexdigest()


def symbols(contract, source):
    defs = {n["id"]: n for n in contract["nodes"]
            if n["nodeType"] in {"FunctionDefinition", "ModifierDefinition"} and n.get("body") is not None}
    edges = {i: edges_for(f, defs) for i, f in defs.items()}
    public = {i for i, f in defs.items() if f["nodeType"] == "FunctionDefinition"
              and f["visibility"] in {"public", "external"}
              and f.get("kind") != "constructor" and not f.get("isConstructor")
              and f.get("stateMutability") not in {"view", "pure"} and not f.get("constant", False)}
    parents = defaultdict(set)
    for p in public:
        for s in reachable(p, edges) & public:
            parents[s].add(p)

    def location(i):
        offset, length, _ = map(int, defs[i]["src"].split(":"))
        return dict(name=defs[i]["name"], line=source.count(b"\n", 0, offset) + 1,
                    end=source.count(b"\n", 0, offset + length - 1) + 1,
                    sha256=digest(source[offset:offset + length]))

    for s, ps in parents.items():
        yield dict(**location(s), parents=sorted((location(p) for p in ps), key=lambda f: f["line"]))


def build(manifest, previous, ast_dirs):
    for p, h in (manifest["inputs"] | manifest["evidence_files"]).items():
        assert digest((ROOT / p).read_bytes()) == h, p
    registry = gzip.decompress((PREV / previous["registry_snapshot"]).read_bytes())
    assert digest(registry) == manifest["registry_sha256"]
    cases = {r["case_id"]: r for r in json.loads(registry)["cases"]}
    refs = read(HERE.parent / "62-protected-object-role-contrast-audit/results/object-role-audit-v1.json")
    scope = set(previous["active_scope_findings"])
    frozen = {u["sha"]: u for u in previous["units"] if u["active_scope"]}
    units = frozen | {u["sha"]: u for u in manifest["supplement_units"]}
    adjudications = read(HERE / "adjudications.json")
    indexed = {}
    inventory = {"target": set(), "base": set()}

    def index(sf, project):
        key = (sf["sha256"], project)
        if key in indexed:
            return indexed[key]
        source = (ROOT / sf["path"]).read_bytes()
        assert digest(source) == sf["sha256"], sf["path"]
        idx = []
        indexed[key] = idx
        if sf["sha256"] not in units:
            return idx
        unit = units[sf["sha256"]]
        ast_path = next(p / (sf["sha256"] + ".json") for p in ast_dirs if (p / (sf["sha256"] + ".json")).is_file())
        contents = ast_path.read_bytes()
        assert digest(contents) == unit["ast_sha256"], sf["path"]
        targets = set(unit.get("names", [])) if unit.get("project") == project else set()
        contracts = [n for n in json.loads(contents)["nodes"] if n.get("contractKind") == "contract"]
        base_ids = {i for c in contracts if c["name"] in targets for i in c["linearizedBaseContracts"]}
        dependency = {n for d in (sf.get("target_scope") or {}).get("dependency_only_sections", [])
                      for n in d["contracts"]}
        for c in contracts:
            name = c["name"]
            if name in dependency or name in unit.get("dependency_only_contracts", []):
                continue
            group = "target" if name in targets else "base" if c["id"] in base_ids else "supplement"
            for s in symbols(c, source):
                if group != "supplement":
                    inventory[group].add((project, name, s["sha256"]))
                idx.append(dict(**s, contract=name, selection=group))
        return idx

    grouped = defaultdict(list)
    for r in refs["records"]:
        ident = r["identity"]
        cid, fid = ident["case_id"], ident["finding_id"]
        if cid + "/" + fid not in scope:
            continue
        ordinal = r["canonical_projection"]["canonical_ordinal"]
        case = cases[cid]
        prefix = Path(case["directory"])
        evidence_path = prefix / "description/assets/evaluation-reference.json"
        finding = next(f for f in read(ROOT / evidence_path)["findings"] if f["id"] == fid)
        source_paths = {}
        hits = []
        for sf in case["source_files"]:
            sha = sf["sha256"]
            local = Path(sf["path"]).relative_to(prefix).as_posix()
            in_sample = sha in frozen and frozen[sha]["project"] == case["project"]
            source_paths[local] = {"sha256": sha, "sampled_source": in_sample, "ast_checked": sha in units}
            locs = [loc for loc in finding["locations"] if loc.get("path") == local]
            for s in index(sf, case["project"]):
                match = [loc for loc in locs
                         if loc.get("function", "").split("(")[0].split(".")[-1].strip() == s["name"]
                         and s["line"] <= loc.get("end_line", 0) and loc.get("start_line", 0) <= s["end"]]
                if match:
                    hits.append(dict(path=sf["path"], **s, roles=sorted({x["role"] for x in match})))
        grouped[ordinal].append(dict(case_id=cid, finding_id=fid, project=case["project"],
                                     reference=evidence_path.as_posix(), files=source_paths, intersections=hits))

    assert len(inventory["target"]) == 44 and len(inventory["base"] | inventory["target"]) == 68
    assert len(grouped) == 120 and sum(map(len, grouped.values())) == 124
    rows = []
    for k, findings in sorted(grouped.items()):
        root_matches = [h for f in findings for h in f["intersections"]
                        if {"root_cause", "entry_point"}.intersection(h["roles"])]
        found = adjudications["matches"].get(str(k))
        assert bool(root_matches) == bool(found), k
        sampled = any(at["sampled_source"] for f in findings for at in f["files"].values())
        status = "no_confirmed_parent" if sampled else "no_sampled_source"
        relation = None
        reason = adjudications["boundary_notes"].get(str(k))
        if found:
            site, = [hit for hit in root_matches if any(p["line"] == found["parent_line"] for p in hit["parents"])]
            parent, = [p for p in site["parents"] if p["line"] == found["parent_line"]]
            status = found["verdict"] if site["selection"] != "supplement" else "outside_selection"
            relation = dict(path=site["path"], contract=site["contract"], parent=parent["name"],
                            parent_line=parent["line"], substep=site["name"], substep_line=site["line"],
                            selection=site["selection"], source_verdict=found["verdict"])
            reason = found["reason"]
        rows.append(dict(mechanism=k, frozen_status=status, reason=reason, relation=relation, findings=findings))
    return dict(registry_version=203, candidate_functions=68, selected_sources=len(frozen),
                ast_checked_sources=len(units), summary=dict(sorted(Counter(r["frozen_status"] for r in rows).items())),
                rows=rows)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--ast-dir", type=Path, action="append",
                     help="Existing hash-verified ASTs; repeat for split caches. Otherwise recompile offline.")
    cli.add_argument("--output", type=Path, help="Write an alternate matrix. Default: verify the frozen result.")
    args = cli.parse_args()
    manifest = read(HERE / "manifest.json")
    previous = read(PREV / "manifest.json")
    if args.ast_dir:
        result = build(manifest, previous, args.ast_dir)
    else:
        sys.path.insert(0, str(HERE.parent / "66-shared-scalar-frequency"))
        from cohort import compile_unit
        units = [u for u in previous["units"] if u["active_scope"]] + manifest["supplement_units"]
        with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(max_workers=3) as pool:
            folder = Path(tmp)
            assert set(pool.map(lambda u: compile_unit(u, folder), units)) == {"ok"}
            result = build(manifest, previous, [folder])
    if args.output:
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    else:
        assert read(HERE / "matrix.json") == result
    print(result["summary"])


if __name__ == "__main__":
    main()
