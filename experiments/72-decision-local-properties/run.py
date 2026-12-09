"""Freeze, verify and submit a bounded local-property benchmark to Decisions."""
import argparse
from collections import Counter
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import time

from dotenv import dotenv_values
import httpx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = HERE / "manifest.json"
MODEL = "gpt-6-luna"
ENDPOINT = "https://api.openai.com/v1/decisions"
SNAPSHOT = "05eaa9e570c2808dcfffa402e8d2dafb760c5b1e4529d5480d571c01683564f9"
INSTRUCTIONS = "只依据所示 Solidity 源码和题目指定的分支。片段未给出决定性信息时选择证据不足。"
EVIDENCE_INSTRUCTIONS = "请选一行最直接给出所问属性的赋值、构造或来源的源码。缺证时选显示该外部依赖的行。只有没有这样的行才选无可引行。"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def serialize(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()


def write_json(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(serialize(obj))
    tmp.replace(path)


def make_request(item, order):
    lines = item["source"]
    fact_values = list(item["choices"])
    line_values = [f"L{i}" for i, line in enumerate(lines, 1) if line.strip()] + ["无可引行"]
    if order == "reverse":
        fact_values.reverse()
        line_values.reverse()
    question = item["question"]
    return {
        "model": MODEL,
        "input": "\n".join(f"L{i} | {line}" for i, line in enumerate(lines, 1)),
        "questions": [
            {"type": "choice", "name": "fact", "instructions": INSTRUCTIONS + question,
             "choices": [{"value": value} for value in fact_values]},
            {"type": "choice", "name": "line", "instructions": question + EVIDENCE_INSTRUCTIONS,
             "choices": [{"value": value} for value in line_values]},
        ],
    }


def build_manifest():
    inputs = ["PROTOCOL.md", "items.json", "real-items.json", "run.py", "score.py"]
    registry_bytes = (ROOT / "datasets/manifest.json").read_bytes()
    if sha(registry_bytes) != SNAPSHOT:
        raise ValueError("Unexpected registry snapshot")
    registry = json.loads(registry_bytes)
    registered = {s["path"]: s["sha256"] for c in registry["cases"] for s in c["source_files"]}
    items = [item for name in inputs[1:3] for item in json.loads((HERE / name).read_bytes())]
    if len({item["id"] for item in items}) != 16 or Counter(i["family"] for i in items) != {"prefix": 8, "binding": 8}:
        raise ValueError("Bad item population")
    if sorted(Counter(i["pair"] for i in items).values()) != [2] * 8:
        raise ValueError("Expected eight pairs")
    for item in items:
        src = item["source"]
        if (len(set(item["choices"])) != 4 or item["choices"].count("证据不足") != 1 or
                not 0 <= item["answer"] < 4 or not item["evidence"] or
                not all(1 <= n <= len(src) for n in item["evidence"])):
            raise ValueError(f"Bad item {item['id']}")
        if ref := item.get("source_ref"):
            path = ref["path"]
            raw = (ROOT / path).read_bytes()
            if (sha(raw) != registered[path] or sha(raw) != ref["sha256"] or
                    raw.decode().splitlines()[ref["start_line"]-1:ref["end_line"]] != src):
                raise ValueError(f"Source mismatch for {item['id']}")
    requests = []
    for order in ("forward", "reverse"):
        for item in items:
            payload = serialize(make_request(item, order))
            requests.append({"item_id": item["id"], "order": order, "sha256": sha(payload)})
    manifest = {
        "experiment": 72, "registry_version": registry["registry_version"], "registry_sha256": SNAPSHOT,
        "model": MODEL, "endpoint": ENDPOINT, "source_scope": "12 generated, 4 registered single-function snippets",
        "budget": {"items": 16, "requests": 32, "questions_per_request": 2, "concurrency": 1},
        "file_hashes": {name: sha((HERE / name).read_bytes()) for name in inputs}, "requests": requests,
    }
    return manifest, {i["id"]: i for i in items}


def run(manifest, items):
    dest = HERE / "responses"
    dest.mkdir(exist_ok=True)
    key = os.environ.get("OPENAI_API_KEY") or dotenv_values(ROOT / ".env", interpolate=False).get("OPENAI_API_KEY")
    if not key:
        raise SystemExit("Missing OPENAI_API_KEY")
    state_path = HERE / "state.json"
    lock = (HERE / ".run.lock").open("a")
    with lock, httpx.Client(timeout=40, follow_redirects=False) as client:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = json.loads(state_path.read_bytes()) if state_path.exists() else {}
        def checkpoint(status, item_key):
            state[item_key] = status
            write_json(state_path, state)
        for planned in manifest["requests"]:
            item_id, order = planned["item_id"], planned["order"]
            ident = f"{item_id}--{order}"
            out = dest / (ident + ".json")
            if out.exists():
                if json.loads(out.read_bytes())["request_sha256"] != planned["sha256"]:
                    raise ValueError(f"Request changed: {ident}")
                continue
            last = state.get(ident)
            if last and last not in ("not_connected", "http_401", "http_403", "http_429"):
                raise SystemExit(f"Prior request delivery or evaluation unresolved: {ident} {last}")
            payload = serialize(make_request(items[item_id], order))
            checkpoint("sending", ident)
            start = time.monotonic()
            try:
                response = client.post(ENDPOINT, content=payload, headers={
                    "Authorization": f"Bearer {key}", "Content-Type": "application/json",
                })
            except (httpx.ConnectError, httpx.ConnectTimeout):
                checkpoint("not_connected", ident)
                raise SystemExit(f"No connection to Decisions: {ident}")
            except httpx.RequestError as error:
                checkpoint("delivery_unknown", ident)
                raise SystemExit(f"Delivery uncertain: {type(error).__name__}")
            if not response.is_success:
                status = f"http_{response.status_code}"
                checkpoint(status, ident)
                try:
                    detail = response.json().get("error", {})
                except (ValueError, AttributeError):
                    detail = {}
                # Only standard error identifiers, never echo response bodies or headers.
                print("Decision service error", ident, status, str(detail.get("code") or "")[:80], file=sys.stderr)
                return 2
            body = response.json()
            write_json(out, {"request_sha256": sha(payload), "elapsed_ms": round((time.monotonic()-start)*1000), "body": body})
            checkpoint("received", ident)
            print(ident, "received", flush=True)
            if body.get("model") != MODEL or len(body.get("answers", [])) != 2:
                raise SystemExit("Unexpected service response")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "check", "run"))
    args = parser.parse_args()
    manifest, items = build_manifest()
    if args.command == "freeze" and not MANIFEST.exists():
        write_json(MANIFEST, manifest)
    if json.loads(MANIFEST.read_bytes()) != manifest:
        raise SystemExit("Frozen materials differ")
    if args.command == "run":
        sys.exit(run(manifest, items))
    print("Verified 16 items, 8 pairs, 32 request identities and registry 203.")
