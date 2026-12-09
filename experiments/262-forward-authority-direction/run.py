"""Prepare a pinned development cohort and replay the C1 attribution review."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
import json
import os
from pathlib import Path
import subprocess
import sys

from review import SCHEMA, attribute

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
previous = import_module("experiments.259-public-forwarding-authority.run")
from src.detection.taint_budget import MAX_OUTPUT_TOKENS, check_request, prepare_request

PRIOR_DIGEST = "2392afb7ea51316c36ac203de5dba2493ef9a986d910afa98215bc64d33d90cd"
# Stable entry identities for the development comparison. No labels or old answers
# are passed to build_request. The last three entries check branch, entry and approval scope.
KEYS = ("afe7d61197889190bc5c", "e16a5a78f294440c343f", "a40e50580440779f496a",
        "d9eb5f986244cd8830ce", "d786e044647a8ae926a3", "0e9f3cc81ea58effe553",
        "61e1fcb2c7392c4e81a4", "d225baaf2f340a03a324")
digest, encoded, freeze, pinned = previous.digest, previous.encoded, previous.freeze, previous.pinned


def build_request(packet):
    body = dict(model=previous.MODEL, reasoning={"effort": previous.EFFORT}, tools=[], store=False,
                input=json.dumps(packet, ensure_ascii=False), instructions=(HERE / "prompt.txt").read_text(),
                text={"format": dict(type="json_schema", name="authorization_direction", strict=True, schema=SCHEMA)})
    return prepare_request(json.dumps(body, ensure_ascii=False).encode())


def generate():
    prior = json.loads(pinned(previous.HERE / "manifest.json", PRIOR_DIGEST))
    rows = json.loads(pinned(previous.HERE / "static.json", prior["static_sha256"]))
    base, _ = previous.cohort()
    selected = {k: [p["id"] for p in rows[k]["paths"] if p["decision"] == "review"] for k in KEYS}
    assert all(k in prior["requests"] and ids for k, ids in selected.items())
    ids = {i for paths in selected.values() for i in paths}
    anchors = json.loads(subprocess.check_output(["node", str(HERE / "anchors.cjs")], input=encoded(sorted(ids))))
    packets = {}
    for key in KEYS:
        task = base[key]
        visible = {(d["file"], int(line.split()[0])) for d in task["documents"] for line in d["lines"]}
        paths = {}
        for path_id in selected[key]:
            facts = anchors[path_id]
            if any((r["file"], r["line"]) not in visible for r in facts["frames"]):
                raise ValueError(f"frozen packet lacks a selected frame: {key}")
            # All new context is a source-derived annotation on lines already in the packet.
            paths["P" + str(len(paths) + 1)] = {
                name: [r for r in values if (r["file"], r["line"]) in visible] for name, values in facts.items()}
        packets[key] = {**task, "review_paths": paths}
    manifest = dict(experiment=262, family="../../misc/planning/detector-families.md#c1-public-forwarding",
                    question="能否把同入口不同方向的授权独立归因，并将效果绑定到选中的普通 CALL？",
                    registry_version=prior["registry_version"], registry_sha256=prior["registry_sha256"],
                    registry_snapshot=prior["registry_snapshot"], input_manifest="../259-public-forwarding-authority/manifest.json",
                    input_manifest_sha256=PRIOR_DIGEST, source_files=prior["source_files"],
                    fixture_files=prior["fixture_files"], neutral_inputs_sha256=prior["neutral_inputs_sha256"],
                    static_sha256=prior["static_sha256"], selection="259 r2 的五个预设目标、两个已知误报和一个正常时间锁入口；全部为开发对照。",
                    evaluation="逐根因匹配；#23 的反向额度单列 #24。逐项核对不同入口或分支及合法控制，独立效果单记。",
                    model=previous.MODEL, effort=previous.EFFORT, max_output_tokens=MAX_OUTPUT_TOKENS,
                    budget={"unique_requests": len(KEYS), "workers": 4, "semantic_retries": 0},
                    files={name: digest((HERE / name).read_bytes()) for name in ("run.py","anchors.cjs","review.py","prompt.txt")},
                    packets_sha256=digest(encoded(packets)), requests={k:digest(build_request(p)) for k,p in packets.items()})
    return manifest, packets


def prepared():
    meta = json.loads((HERE / "manifest.json").read_bytes())
    for name, expected in meta["files"].items():
        pinned(HERE / name, expected)
    packets = json.loads(pinned(HERE / "packets.json", meta["packets_sha256"]))
    if set(packets) != set(KEYS) or set(meta["requests"]) != set(KEYS):
        raise ValueError("scope mismatch")
    bodies = {k: build_request(p) for k,p in packets.items()}
    for k, body in bodies.items():
        check_request(body, meta["requests"][k])
    return meta, packets, bodies


def send():
    import httpx
    from dotenv import load_dotenv
    sys.path.insert(0, str(HERE.parent / "200-taint-orphan-recovery"))
    from recovery import submit
    meta, _, bodies = prepared()
    load_dotenv(ROOT / ".env")
    with httpx.Client(timeout=httpx.Timeout(360, connect=20), follow_redirects=False) as client:
        def one(key):
            body = bodies[key]
            check_request(body, meta["requests"][key])
            attempt = submit(body, HERE / "receipts", client, lambda: os.getenv("OPENAI_API_KEY"))
            state = attempt["state"]
            if state == "received":
                state = json.loads(attempt["raw_response"])["status"]
            print(key, state, flush=True)
            return state
        with ThreadPoolExecutor(max_workers=meta["budget"]["workers"]) as pool:
            return all(s == "completed" for s in list(pool.map(one, KEYS)))


def reports():
    meta, packets, _ = prepared()
    out = {}
    for k, h in meta["requests"].items():
        path = HERE / "receipts" / f"{h}-taint.json"
        row = out[k] = {"status": "missing", "verdict": None}
        if not path.exists():
            continue
        raw = path.read_bytes()
        journal = json.loads(raw)
        assert journal["request_sha256"] == h
        attempt = journal["attempts"][-1]
        row.update(status=attempt["state"], receipt_sha256=digest(raw))
        if row["status"] != "received":
            continue
        response = json.loads(attempt["raw_response"])
        row.update(status=response["status"], incomplete_details=response.get("incomplete_details"))
        if response["status"] != "completed":
            continue
        texts = [c["text"] for m in response["output"] if m["type"] == "message"
                 for c in m["content"] if c["type"] == "output_text"]
        if len(texts) != 1:
            row["status"] = "no_structured_answer"
            continue
        answer = json.loads(texts[0])
        row.update(attribute(packets[k], answer), choice=answer["choice"])
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "verify", "run", "inspect"])
    args = parser.parse_args()
    if args.action == "run":
        sys.exit(0 if send() else 1)
    elif args.action == "inspect":
        print(json.dumps(reports(), ensure_ascii=False, indent=2))
    else:
        manifest, packets = generate()
        for name, data in [("packets.json", encoded(packets)), ("manifest.json", encoded(manifest))]:
            if args.action == "prepare":
                freeze(HERE / name, data)
            else:
                pinned(HERE / name, digest(data))
        prepared()
        print(len(packets), "verified labeled-free review packets")
