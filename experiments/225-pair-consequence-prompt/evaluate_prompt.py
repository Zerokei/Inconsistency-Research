"""Replay the 214 cohort with only the audit instructions changed."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASELINE = HERE.parent / "214-pair-split-evaluation"
spec = importlib.util.spec_from_file_location("pair_eval_214", BASELINE / "evaluate.py")
baseline_evaluator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline_evaluator)
# Reuse the frozen request transport, classifier, and scoring in a new receipt directory.
baseline_evaluator.HERE = HERE
split = baseline_evaluator.split
transport = split.parent.transport


def materials():
    baseline = transport.read(BASELINE / "manifest.json")
    baseline_jobs = list(split.jobs())
    assert [transport.sha(body) for _, _, body in baseline_jobs] == baseline["requests"]
    prompt = (HERE / "prompt.txt").read_text()
    jobs = []
    for pair, packet, original in baseline_jobs:
        payload = json.loads(original)
        assert payload["instructions"] != prompt
        payload["instructions"] = prompt
        jobs.append((pair, packet, transport.encode(payload)))
    assert len(jobs) == 17
    return baseline, jobs


def score(jobs, live):
    rows = [baseline_evaluator.result(job) for job in jobs]
    counts = Counter(row["status"] for row in rows)
    print(dict(counts), flush=True)
    if counts["pending"] or counts["dispatching"]:
        return

    response_ids = [row["response_id"] for row in rows if "response_id" in row]
    assert len(response_ids) == len(set(response_ids))
    baselines = transport.read(BASELINE / "results.json")
    for row, prior in zip(rows, baselines, strict=True):
        assert row["pair"] == prior["pair"]
        row.update(gt=prior["gt"], development=prior["development"],
                   previous={key: prior.get(key) for key in
                             ("status", "implementation", "applicability", "verdict")})
    groups = {
        "all": rows,
        "development": [row for row in rows if row["development"]],
        "outside": [row for row in rows if not row["development"]],
    }
    scores = {group: baseline_evaluator.summarize(items) for group, items in groups.items()}
    for filename, value in (("results.json", rows), ("scores.json", scores)):
        path = HERE / filename
        if live and not path.exists():
            transport.write_once(path, value)
        assert transport.read(path) == value
    print(json.dumps(scores["all"], ensure_ascii=False))


def main(action):
    baseline, jobs = materials()
    manifest = {key: baseline[key] for key in ("registry_version", "registry_sha256", "source_manifest",
                "source_manifest_sha256", "model", "effort", "max_output_tokens", "selection",
                "budget", "scoring", "judgments_sha256", "classifier_sha256")}
    assert transport.digest(split.HERE / "review_pair.py") == manifest["classifier_sha256"]
    assert transport.digest(split.parent.PRIOR / "judgments.json") == manifest["judgments_sha256"]
    manifest.update(
        experiment=225, treatment="Only the instructions field changes from 214",
        baseline_manifest_sha256=transport.digest(BASELINE / "manifest.json"),
        baseline_results_sha256=transport.digest(BASELINE / "results.json"),
        baseline_scores_sha256=transport.digest(BASELINE / "scores.json"),
        baseline_runner_sha256=transport.digest(BASELINE / "evaluate.py"),
        runner_sha256=transport.digest(Path(__file__)),
        prompt_sha256=transport.digest(HERE / "prompt.txt"),
        requests=[transport.sha(body) for _, _, body in jobs],
    )
    path = HERE / "manifest.json"
    if action == "freeze" and not path.exists():
        transport.write_once(path, manifest)
    assert transport.read(path) == manifest
    if action == "run":
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(baseline_evaluator.send, jobs))
    score(jobs, action == "run")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "verify"))
    main(parser.parse_args().action)
