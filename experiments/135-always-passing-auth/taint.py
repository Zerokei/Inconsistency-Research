"""Freeze, dispatch and replay one tool-free authorization review per guard."""
import argparse
import gzip
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "103-init-full-replay"))
import replay as transport

FIELDS = {
    "task_id": {"type": "string"},
    "verdict": {"type": "string", "enum": ["confirmed", "excluded", "unresolved"]},
    "root": {"type": "string"},
    "effect": {"type": "string"},
    "conditions": {"type": "string"},
    "evidence_ids": {"type": "array", "items": {"type": "string"}},
}
SCHEMA = {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False}


def jobs():
    cfg = transport.read(HERE / "manifest.json")
    corpus = HERE / "candidates.json.gz"
    prompt_file = HERE / cfg["prompt"]
    reports = json.loads(gzip.decompress(corpus.read_bytes()))
    tasks = {}
    for project in reports:
        for row in project["tasks"]:
            packet = row["packet"]
            key = packet["task_id"]
            if key in tasks or key != row["key"]:
                raise ValueError("Duplicate or inconsistent task identity")
            body = transport.encode(transport.payload(packet, prompt_file.read_text(), cfg, SCHEMA))
            if b"datasets/test_cases/" in body:
                raise ValueError("Dataset paths in model input")
            tasks[key] = (body, {s["id"] for s in packet["source"]})
    pins = ["manifest.json", "prompt.txt", "proof.cjs", "detector.cjs", "build.cjs", "taint.py", "candidates.json.gz"]
    lock = {"files": {p: transport.digest(HERE / p) for p in pins},
            "requests": {k: transport.sha(b) for k, (b, _) in tasks.items()}}
    return tasks, lock


def review(item, offline):
    key, (body, sources) = item
    receipt = transport.request(key, "taint", body, offline)
    status = receipt["status"]
    if status == "completed":
        answer = receipt["answer"]
        if (set(answer) != set(FIELDS) or answer["task_id"] != key or
            answer["verdict"] not in FIELDS["verdict"]["enum"] or
            not set(answer["evidence_ids"]) <= sources or
            (answer["verdict"] == "confirmed" and
             ("s1" not in answer["evidence_ids"] or not answer["root"].strip() or not answer["effect"].strip()))):
            status = "invalid_answer"
    result = {"task": key, "status": status}
    if status == "completed":
        result["answer"] = receipt["answer"]
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=["freeze", "run", "verify"])
    args = ap.parse_args()
    tasks, lock = jobs()
    lockfile = HERE / "lock.json"
    if args.action == "freeze" and not lockfile.exists():
        transport.write_once(lockfile, lock)
    if transport.read(lockfile) != lock:
        raise ValueError("Frozen requests or implementation changed")
    if args.action == "freeze":
        print(f"{len(tasks)} requests frozen")
        return
    offline = args.action == "verify"
    transport.HERE = HERE
    (HERE / "receipts").mkdir(exist_ok=True)
    items = list(tasks.items())
    first = review(items[0], offline) if items else None
    if first and first["status"] in ("dns_failure", "http_error", "unknown", "started") and not offline:
        raise SystemExit(f"Provider check: {first['status']}")
    with ThreadPoolExecutor(max_workers=6) as pool:
        rest = list(pool.map(lambda item: review(item, offline), items[1:]))
    result = ([first] if first else []) + rest
    output = HERE / "taint-results.json"
    if offline or output.exists():
        if transport.read(output) != result:
            raise ValueError("Answer replay differs")
    else:
        transport.write_once(output, result)
    from collections import Counter
    print(dict(Counter(r.get("answer", {}).get("verdict", r["status"]) for r in result)))


if __name__ == "__main__":
    main()
