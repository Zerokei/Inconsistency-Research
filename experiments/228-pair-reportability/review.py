"""Replay the 17 frozen pairs with a reportability decision and independent severity."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "225-pair-consequence-prompt"
sys.path.insert(0, str(BASE))
import evaluate_prompt as previous

split = previous.split
transport = previous.transport
IMPL = ["different", "equivalent", "unknown"]
REPORT = ["report", "dismiss", "insufficient"]
LEVEL = ["informational", "low", "medium", "high", "undetermined"]


def judgment(options):
    return split.obj({"status": split.enum(options), "reason": {"type": "string"},
                      "missing": {"type": "string"}, "evidence": {"type": "array", "items": split.CITATION}})


SCHEMA = split.obj({"implementation": judgment(IMPL), "reportability": judgment(REPORT),
                    "severity": split.obj({"level": split.enum(LEVEL), "reason": {"type": "string"}})})


def prepare():
    old = transport.read(BASE / "manifest.json")
    _, parents = previous.materials()
    assert [transport.sha(body) for _, _, body in parents] == old["requests"]
    registry = HERE.parent / "203-guarded-write-pair-volume"
    assert transport.digest(registry / "manifest.json") == old["source_manifest_sha256"]
    assert transport.sha(gzip.decompress((registry / "registry.json.gz").read_bytes())) == old["registry_sha256"]
    judgments = split.parent.PRIOR / "judgments.json"
    assert transport.digest(judgments) == old["judgments_sha256"]
    prompt = (HERE / "prompt.txt").read_text()
    jobs = []
    for pair, packet, body in parents:
        payload = json.loads(body)
        payload["instructions"] = prompt
        payload["text"]["format"]["schema"] = SCHEMA
        jobs.append((pair, packet, transport.encode(payload)))
    manifest = {key: old[key] for key in ("registry_version", "registry_sha256", "source_manifest",
                "source_manifest_sha256", "model", "effort", "max_output_tokens", "selection", "budget", "judgments_sha256")}
    manifest.update(experiment=228, question="报告价值与危害分开判断后，两项漏报及新增误报如何变化？",
                    treatment="Change instructions and response schema. Preserve the exact input string and model settings.",
                    scoring="Alarm on report alone, independent of severity. Use 207 predicate-level labels, pair precision, unique reachable GT recall and pair-level FP changes against 225.",
                    baseline_manifest_sha256=transport.digest(BASE / "manifest.json"),
                    baseline_results_sha256=transport.digest(BASE / "results.json"),
                    runner_sha256=transport.digest(Path(__file__)), prompt_sha256=transport.digest(HERE / "prompt.txt"),
                    schema_sha256=transport.sha(transport.encode(SCHEMA)),
                    requests=[transport.sha(body) for _, _, body in jobs])
    assert len(set(manifest["requests"])) == len(jobs) == 17
    return jobs, manifest


def classify(packet, answer):
    positions = split.parent.lines(packet)
    if not isinstance(answer, dict) or set(answer) != set(SCHEMA["properties"]):
        raise ValueError("expected three judgments")
    for axis, options in (("implementation", IMPL), ("reportability", REPORT)):
        item = answer[axis]
        if not isinstance(item, dict) or set(item) != {"status", "reason", "missing", "evidence"}:
            raise ValueError("invalid judgment fields")
        if item["status"] not in options or not isinstance(item["reason"], str) or not item["reason"].strip():
            raise ValueError("invalid judgment or empty reason")
        if not isinstance(item["missing"], str) or (item["status"] == options[-1] and not item["missing"].strip()):
            raise ValueError("missing evidence gap")
        citations = item["evidence"]
        if not isinstance(citations, list) or (item["status"] != options[-1] and not citations):
            raise ValueError("missing source evidence")
        for citation in citations:
            if (not isinstance(citation, dict) or set(citation) != {"unit", "line", "side"}
                    or type(citation["line"]) is not int or (citation["unit"], citation["line"]) not in positions
                    or citation["side"] not in ("A", "B", "context")):
                raise ValueError("invalid source anchor")
        if axis == "implementation" and item["status"] != "unknown":
            if not {"A", "B"} <= {citation["side"] for citation in citations}:
                raise ValueError("missing side in implementation evidence")
    severity = answer["severity"]
    if (not isinstance(severity, dict) or set(severity) != {"level", "reason"} or severity["level"] not in LEVEL
            or not isinstance(severity["reason"], str) or not severity["reason"].strip()):
        raise ValueError("invalid severity")
    return dict(implementation=answer["implementation"]["status"], reportability=answer["reportability"]["status"],
                severity=severity["level"], answer=answer)


def result(job):
    pair, packet, body = job
    path = HERE / "receipts" / f"{pair:02}.json"
    row = dict(pair=pair, status="pending")
    if not path.exists():
        return row
    record = transport.read(path)
    assert record["pair"] == pair and record["request_sha256"] == transport.sha(body) and len(record["attempts"]) == 1
    attempt = record["attempts"][0]
    row["status"] = attempt["state"]
    if row["status"] == "received":
        raw = json.loads(attempt["raw_response"])
        row.update(status=raw["status"], response_id=raw["id"], model=raw["model"], usage=raw.get("usage"))
        if raw["status"] == "completed":
            try:
                row.update(classify(packet, transport.unpack(raw)))
            except (ValueError, KeyError, TypeError) as exc:
                row.update(status="invalid_answer", error=str(exc))
    return row


def summarize(rows):
    alarms = [r for r in rows if r.get("reportability") == "report"]
    true_pairs = [r["pair"] for r in alarms if r["gt"]]
    false_pairs = {r["pair"] for r in alarms if not r["gt"]}
    old_false = {r["pair"] for r in rows if r["baseline_alarm"] and not r["gt"]}
    targets = {r["gt"] for r in rows if r["gt"]}
    hits = {r["gt"] for r in alarms if r["gt"]}
    return dict(pairs=len(rows), valid=sum(r["status"] == "completed" for r in rows),
                alarms=[r["pair"] for r in alarms], tp_pairs=true_pairs, fp_pairs=sorted(false_pairs),
                new_fp=sorted(false_pairs-old_false), retained_fp=sorted(false_pairs & old_false),
                removed_fp=sorted(old_false-false_pairs), net_fp=len(false_pairs)-len(old_false),
                gt=sorted(hits, key=int), fn=sorted(targets-hits, key=int),
                precision=len(true_pairs)/len(alarms) if alarms else None, recall=len(hits)/len(targets) if targets else None,
                reported_severity=Counter(r["severity"] for r in alarms))


def main(action):
    jobs, manifest = prepare()
    path = HERE / "manifest.json"
    if action == "freeze" and not path.exists():
        transport.write_once(path, manifest)
    assert transport.read(path) == manifest
    if action == "freeze":
        print("17 inputs frozen", flush=True)
        return
    if action == "run":
        engine = previous.baseline_evaluator
        engine.HERE = HERE
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(engine.send, jobs))
    rows = [result(job) for job in jobs]
    counts = Counter(r["status"] for r in rows)
    print(dict(counts), flush=True)
    if action == "status":
        return
    if counts["pending"] or counts["dispatching"]:
        raise SystemExit("Batch still incomplete")
    ids = [r["response_id"] for r in rows if "response_id" in r]
    assert len(set(ids)) == len(ids)
    for row, prior, label in zip(rows, transport.read(BASE / "results.json"),
                                 transport.read(split.parent.PRIOR / "judgments.json"), strict=True):
        assert row["pair"] == prior["pair"] == label["pair"] and prior["gt"] == label["gt"]
        row.update(gt=label["gt"], development=prior["development"], baseline_alarm=prior["verdict"] == "confirmed")
    scores = {"all": summarize(rows), "development": summarize([r for r in rows if r["development"]]),
              "outside": summarize([r for r in rows if not r["development"]])}
    for filename, value in (("results.json", rows), ("scores.json", scores)):
        path = HERE / filename
        if action == "run" and not path.exists():
            transport.write_once(path, value)
        assert transport.read(path) == value
    print(json.dumps(scores["all"], ensure_ascii=False))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("freeze", "run", "status", "verify"))
    main(cli.parse_args().action)
