"""Recompile frozen Solidity, then project declarations before running the matcher."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile

from extract import inspect_entry, nodes, project

HERE = Path(__file__).resolve().parent
BUILD = HERE.parent / "313-role-graph-project-solve"
sys.path.insert(0, str(BUILD))
import run as compiler
from corpus import read, sha, source_bytes


def run_build(task):
    job, profile = task
    build = compiler.one_compile(job, profile, None)
    if build["uncompiled"] or build["codegen_errors"]:
        raise RuntimeError((job, build["uncompiled"], build["codegen_errors"]))
    hits, entries = [], 0
    files = {s["path"]: s["sha256"] for s in profile["sources"]}
    for group in build["groups"]:
        raw = read(compiler.CACHE / (group["ast_sha256"] + ".json.gz"))
        decl, source_map, eligible = {}, {}, []
        for file, unit in raw.items():
            tree = unit["ast"]
            for n in nodes(tree):
                source_map[n["id"]] = (file, n)
            anon = project(tree)
            decl.update((n["id"], n) for n in nodes(anon))
            if file in group["production"]:
                eligible.extend(n for n in nodes(anon) if n["nodeType"] == "FunctionDefinition"
                                and n.get("kind") == "function" and n.get("body")
                                and n["visibility"] in ("public", "external"))

        def location(i):
            file, n = source_map[i]
            start = int(n["src"].split(":")[0])
            return source_bytes(files[file])[:start].count(b"\n") + 1

        entries += len(eligible)
        for fn in eligible:
            for binding in inspect_entry(fn, decl):
                file, raw_fn = source_map[fn["id"]]
                item = dict(file=file, entry=raw_fn["name"], line=location(fn["id"]), **binding)
                for k in ("payments", "uses"):
                    if k in item:
                        item[k] = [location(i) for i in item[k]]
                for k in ("helper", "credit"):
                    if k in item:
                        item[k] = location(item[k])
                hits.append(item)
    return dict(job=job, compiler=build["compiler"], config_sha256=profile["config_sha256"],
                sources=files, ast=[g["ast_sha256"] for g in build["groups"]], entries=entries, hits=hits)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    manifest = read(HERE / "manifest.json")
    inputs = read(BUILD / "inputs.json.gz")
    for path, digest in manifest["pinned"].items():
        if sha((HERE.parents[1] / path).read_bytes()) != digest:
            raise ValueError(path)
    tasks = [(key, p) for key in manifest["scopes"] for p in inputs[key]["profiles"]]
    with tempfile.TemporaryDirectory() as tmp:
        compiler.CACHE = Path(tmp)
        with ThreadPoolExecutor(max_workers=2) as pool:
            rows = list(pool.map(run_build, tasks))
    dest = HERE / "results.json"
    if args.record:
        dest.write_text(json.dumps(rows, indent=2) + "\n")
    elif rows != read(dest):
        raise ValueError("Fresh results differ from the recorded run")
    for row in rows:
        print(row["job"], row["entries"], row["hits"])


if __name__ == "__main__":
    main()
