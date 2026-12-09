"""Replay all A inventories before pairing, then compare saved evidence with frozen reviews."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
ROOT = EXP.parent
OLD = EXP / "202-intercontract-guarded-writes"


def read(path):
    return json.loads(path.read_bytes())


def check(data, digest):
    if sha256(data).hexdigest() != digest:
        raise ValueError("snapshot hash mismatch: " + digest)


def helpers(tmp):
    # Only the single-entry fact extractors are needed. The historical modules
    # do not export them. Copy their exact verified definitions to temporary modules.
    lib = tmp / "facts"
    lib.mkdir()
    lock = read(OLD / "lock.json")
    for name in ("146-chiral-path-retrieval", "73-smt-path-feasibility"):
        (tmp / name).symlink_to(EXP / name, target_is_directory=True)
    rank = EXP / "196-guarded-write-pairs/rank.cjs"
    cross = OLD / "external.cjs"
    for p in (rank, cross, OLD / "guards.cjs", EXP / "116-cross-contract-source-authorization/source-ast.cjs",
              EXP / "146-chiral-path-retrieval/graph.cjs", EXP / "73-smt-path-feasibility/ast.cjs"):
        check(p.read_bytes(), lock[str(p.relative_to(ROOT))])
    src = rank.read_text()
    (lib / "local.cjs").write_text("'use strict';\n"
        "const {summarize, params, norm} = require('../146-chiral-path-retrieval/graph.cjs');\n" +
        src[src.index("function lookup("):src.index("function compare(")] + "module.exports = {summary};\n")
    (lib / "remote.cjs").write_text(cross.read_text().split("function rankedExternal(", 1)[0]
                                     + "module.exports = {externalFacts};\n")
    return lib


def bundle(sample, folder):
    folder.mkdir()
    units = []
    for source in sample["sources"]:
        data = (ROOT / source["path"]).read_bytes()
        check(data, source["sha256"])
        (folder / source["neutral"]).write_bytes(data)
        units.append(dict(path=source["neutral"], unit=source["path"].split("/buggy/")[1],
                          sha256=source["sha256"], target_scope=source["target_scope"]))
    (folder / "units.json").write_text(json.dumps(units))


def evidence_key(pair):
    return (pair["a"], pair["b"], tuple(pair["locations"]["a"]), tuple(pair["locations"]["b"]),
            tuple(sorted(json.dumps(e, sort_keys=True) for e in pair["evidence"])))


def score(samples, out):
    queue = read(EXP / "205-all-pair-review/queue.json")
    judgments = read(EXP / "207-pair-taint/judgments.json")
    results = []
    for sample in samples:
        name, case = sample["sample"], sample["case"]
        old = read(OLD / "rankings" / (name + ".json"))
        new = read(out / (name + "-pairs.json"))
        seeds = read(out / (name + "-seeds.json"))
        assert len(old) == len(new) == len(seeds)
        observed = set()
        for group, baseline, seed in zip(new, old, seeds, strict=True):
            assert seed["entries"] == baseline["entryCount"]
            assert group["contract"] == baseline["contract"]
            assert group["location"] == [baseline["unit"], baseline["start"]]
            expected = [d for pair in baseline["candidates"] for d in pair["directions"]]
            assert Counter(map(evidence_key, group["pairs"])) == Counter(map(evidence_key, expected)), name
            observed.update((group["contract"], d["a"], d["b"]) for d in group["pairs"])
        matched = []
        other = []
        for q, j in zip(queue, judgments, strict=True):
            if case not in q["cases"]:
                continue
            identity = (q["contract"], q["a"], q["b"])
            assert identity in observed
            assert (j["applicability"] == "supported") == (j["gt"] == str(sample["mechanism"]))
            (matched if j["applicability"] == "supported" else other).append(identity)
        assert len(observed) == len(matched) + len(other)
        results.append(dict(sample=name, case=case, entries=sum(c["entries"] for c in seeds),
            seeds=sum(len(c["seeds"]) for c in seeds), paired_a=len({i[:2] for i in observed}),
            pairs=len(observed), target_entries=len({i[:2] for i in matched}), matched=matched, other=other))
    return results


def run(out):
    manifest = read(HERE / "manifest.json")
    check((ROOT / manifest["scope_manifest"]).read_bytes(), manifest["scope_sha256"])
    check(gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes()), manifest["registry_sha256"])
    assert manifest["samples"] == read(ROOT / manifest["scope_manifest"])["samples"]
    with TemporaryDirectory() as base:
        tmp = Path(base)
        lib = helpers(tmp)
        for i, sample in enumerate(manifest["samples"]):
            bundle(sample, tmp / str(i))
        for stage in ("seeds", "pairs"):
            for i, sample in enumerate(manifest["samples"]):
                prefix = sample["sample"]
                args = ["node", str(HERE / "detect.cjs"), stage, str(tmp / str(i)), str(lib)]
                if stage == "pairs":
                    args.append(str(out / (prefix + "-seeds.json")))
                (out / f"{prefix}-{stage}.json").write_bytes(subprocess.check_output(args))
    for name, digest in manifest["evaluation_sha256"].items():
        check((ROOT / name).read_bytes(), digest)
    results = score(manifest["samples"], out)
    (out / "scores.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    for r in results:
        print(r["case"], r["entries"], r["seeds"], r["paired_a"], r["pairs"], len(r["matched"]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", type=Path, help="create results in a new directory")
    args = cli.parse_args()
    if args.write:
        args.write.mkdir(exist_ok=False)
        run(args.write)
    else:
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            run(out)
            saved = HERE / "results"
            assert {p.name for p in out.iterdir()} == {p.name for p in saved.iterdir()}
            for p in out.iterdir():
                assert p.read_bytes() == (saved / p.name).read_bytes(), p.name
