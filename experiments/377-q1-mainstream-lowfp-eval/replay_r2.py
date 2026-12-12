"""Reproduce R2 from immutable models and independently recorded source decisions."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json

from replay import HERE, RESULTS, read, write, run, sha, json_sha

OUT = HERE / "results_r2"


def verified_index():
    manifest = read(HERE / "manifest_r2.json")
    if sha(HERE / "manifest.json") != manifest["parent_manifest_sha256"]:
        raise ValueError("R1 manifest changed")
    parent = read(HERE / "manifest.json")
    for pkg in parent["packages"]:
        folder = HERE / "inputs" / pkg["package"]
        for name, pin in pkg["seal"]["files"]:
            if sha(folder / name) != pin:
                raise ValueError(folder / name)
    historical = parent["evaluation"]
    for folder, pins in (("models", historical["models"]), ("results", historical["results_sha256"])):
        actual = {p.name: sha(p) for p in (HERE / folder).glob("*.json")}
        if pins != actual:
            raise ValueError(folder)
    if historical["review_sha256"] != sha(HERE / "review.json"):
        raise ValueError("R1 review changed")
    models = read(OUT / "model_hashes.json")
    review = read(OUT / "use_review.json")
    if review["model_sha256"] != models or set(models) != set(manifest["seals"]):
        raise ValueError("Unreviewed model inventory")
    candidates = set()
    accepted = defaultdict(list)
    for key, digest in models.items():
        folder = HERE / "inputs_r2" / key
        for name, pin in manifest["seals"][key]["files"]:
            if sha(folder / name) != pin:
                raise ValueError(folder / name)
        model = HERE / "models_r2" / (key + "_paths.json")
        if sha(model) != digest:
            raise ValueError(model)
        for case in read(model)["cases"]:
            candidates.update((key, case["case_id"], json_sha(case), proof) for proof in case.get("use_proofs", {}))
    for r in review["reviews"]:
        candidates.remove((r["package"], r["path"], r["case_sha256"], r["proof"]))
        if r["decision"] == "verified":
            accepted[r["case_sha256"]].append(r["proof"])
        elif r["decision"] != "rejected":
            raise ValueError(r)
    if candidates:
        raise ValueError("Unreviewed receipts")
    return dict(accepted)


def evaluate(pkg):
    model = HERE / "models_r2" / (pkg + "_paths.json")
    folder = HERE / "inputs_r2" / pkg
    run(str(folder / "validate_model.py"), str(folder), str(model))
    flags = ["--verified-uses", str(OUT / "verified_uses.json"), "--json"]
    suite = json.loads(run("-m", "q1_graph", "suite", str(model), *flags))
    rows = []
    for original, bulk in zip(read(model)["cases"], suite["cases"], strict=True):
        cid = original["case_id"]
        one = json.loads(run("-m", "q1_graph", "case", str(model), "--case-id", cid, *flags))
        if one != bulk or one["case_id"] != cid:
            raise ValueError((pkg, cid))
        rows.append(dict(id=cid, verdict=one["report"]["verdict"], extraction_status=original["extraction_status"],
                         case_sha256=json_sha(original), result_sha256=json_sha(one),
                         checked_edges=one["report"]["checked_edges"], non_q1_edges=one["report"]["non_q1_edges"],
                         rejected_evidence=one["graph"]["rejected_evidence"]))
    counts = dict(Counter(r["verdict"] for r in rows))
    verdict = next(v for v in ("SUSPICIOUS", "INCOMPLETE", "SAFE", "PATH_INFEASIBLE") if v in counts)
    return dict(package=pkg, paths=rows, verdict=verdict, counts=counts, suite_sha256=json_sha(suite))


def main():
    write(OUT / "verified_uses.json", verified_index())
    with ThreadPoolExecutor(4) as pool:
        packages = list(pool.map(evaluate, sorted(read(OUT / "model_hashes.json"))))
    latest = {p["package"]: p for p in read(RESULTS / "eval_summary.json")["packages"]}
    latest.update((p["package"], p) for p in packages)
    baseline = read(HERE / "manifest.json")["evaluation"]
    matches = sum(p["verdict"] == "SAFE" for p in latest.values())
    delta = matches - baseline["matched"]
    old_scores = baseline["latest"]
    new_scores = dict(old_scores, matched=old_scores["matched"] + delta,
                      controls=[old_scores["controls"][0] + delta, old_scores["controls"][1]])
    write(OUT / "eval_summary.json", dict(packages=packages,
          joint_benchmark=dict(R1=old_scores, R2=new_scores),
          round_comparison=dict(R1=[baseline["matched"], len(latest)], R2=[matches, len(latest)]),
          matched=matches, cases=len(latest),
          path_counts=dict(Counter(r["verdict"] for p in latest.values() for r in p["paths"])),
          extraction_counts=dict(Counter(r["extraction_status"] for p in latest.values() for r in p["paths"])),
          model_hashes_sha256=sha(OUT / "model_hashes.json"), review_sha256=sha(OUT / "use_review.json"),
          verified_uses_sha256=sha(OUT / "verified_uses.json")))
    verified_index()


if __name__ == "__main__":
    main()
