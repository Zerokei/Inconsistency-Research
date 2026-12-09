"""Freeze a paired C1 replay, dispatch only retained entries, or verify it offline."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / "108-forward-recall-retest"
sys.path.insert(0, str(HERE.parent / "_shared"))
from src.detection.taint_budget import MAX_OUTPUT_TOKENS, check_request, prepare_request

BASE_MANIFEST = "7e208db8c1b7800183ba297b3b5bb7ada573fdacf402b45769b7b70424cce7a9"
MODEL = "gpt-6-luna"
EFFORT = "high"
MAX_TURNS = 30


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode()


def pinned(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"frozen identity mismatch: {path}")
    return data


def freeze(path, raw):
    path.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(raw)
            stream.flush()
            try:
                os.link(tmp, path)
            except FileExistsError:
                if path.read_bytes() != raw:
                    raise ValueError(f"frozen artifact differs: {path}")
        finally:
            tmp.unlink()


def obj(fields):
    return dict(type="object", properties=fields, required=list(fields), additionalProperties=False)


def array(item):
    return dict(type="array", items=item)


def request(packet):
    string = {"type": "string"}
    effect = obj({
        "authority": dict(type="string", enum=["holder_allowance", "managed_assets", "downstream_role",
                                              "position_approval", "other"]),
        "asset_or_object": string, "decision": string, "authorized_party_and_boundary": string,
        "conditions": string,
        "references": array(obj({"file": string, "line": {"type": "integer"}})),
    })
    schema = obj({"verdict": dict(type="string", enum=["confirmed", "refuted", "unresolved"]),
                  "selector_authority": string, "effects": array(effect),
                  "independent_effect": string, "missing_or_legal_basis": string})
    body = dict(model=MODEL, reasoning={"effort": EFFORT}, tools=[], store=False,
                instructions=(HERE / "prompt.txt").read_text(),
                input=json.dumps(packet, ensure_ascii=False),
                text={"format": dict(type="json_schema", name="authority_review", strict=True, schema=schema)})
    return prepare_request(json.dumps(body, ensure_ascii=False).encode())


def cohort():
    meta = json.loads(pinned(BASE / "manifest.json", BASE_MANIFEST))
    archive = gzip.decompress((BASE / meta["registry_snapshot"]).read_bytes())
    assert digest(archive) == meta["registry_sha256"]
    registry = json.loads(archive)
    assert registry["registry_version"] == meta["registry_version"]
    registered = {s["path"]: s for case in registry["cases"]
                  if case["directory"].startswith("datasets/test_cases/") for s in case.get("source_files", [])}
    for name, identity in meta["source_files"].items():
        assert registered[name]["sha256"] == identity["sha256"]
        assert registered[name].get("target_scope") == identity["target_scope"]
        pinned(ROOT / name, identity["sha256"])
    for name, expected in meta["fixture_files"].items():
        pinned(ROOT / name, expected)
    return json.loads(pinned(BASE / "inputs.json", meta["tasks_sha256"])), meta


def generate():
    packets, base = cohort()
    rows = json.loads(subprocess.check_output(["node", str(HERE / "static.cjs")]))
    paths = {(r["source"][:10], r["line"], r["signature"]): r for r in rows}
    identities = [tuple(p["observations"]["entry"]) for p in packets.values()]
    if set(paths) != set(identities) or len(identities) != len(paths) or len(rows) != len(paths):
        raise ValueError("static cohort and neutral packets disagree")
    entries = {k: paths[tuple(p["observations"]["entry"])] for k, p in packets.items()}
    requests = {k: request(packets[k]) for k, row in entries.items() if row["decision"] == "review"}
    assert len(requests) <= MAX_TURNS
    first = json.loads((HERE / "r1/manifest.json").read_bytes())
    if any(first["requests"].get(k) != digest(raw) for k, raw in requests.items()):
        raise ValueError("static revision changed the semantic request cohort")
    manifest = dict(experiment=259, revision="r2", registry_version=base["registry_version"], registry_sha256=base["registry_sha256"],
                    registry_snapshot="../108-forward-recall-retest/registry-217.json.gz",
                    source_manifest="../108-forward-recall-retest/manifest.json", source_manifest_sha256=BASE_MANIFEST,
                    source_files=base["source_files"], fixture_files=base["fixture_files"],
                    question="新 C1 在冻结入口上能减少送审并正确区分不同的受托权限吗？",
                    selection="108 的全部 30 个已知入口；复用 71 v5 / SMT v2 已冻结的普通 CALL 结构路径。",
                    static_registry_versions=[204, 205], neutral_inputs_sha256=base["tasks_sha256"],
                    evaluation="逐根因匹配 108 的五个预设直接目标，条件项、同入口其他根因与未裁决报警另计；开发回放。",
                    family="../../misc/planning/detector-families.md#c1-public-forwarding",
                    model=MODEL, effort=EFFORT, max_output_tokens=MAX_OUTPUT_TOKENS, max_semantic_turns=MAX_TURNS,
                    transport="Reuse exact r1 OpenAI Responses receipts for retained entries; no extra semantic turns.",
                    static_development="r2 strengthens proof preconditions and recognizes a reverting caller check following r1 review.",
                    original_archive_sha256=digest((HERE / "static-r1.tar.gz").read_bytes()),
                    code_sha256={f: digest((HERE / f).read_bytes()) for f in ["authority.cjs", "static.cjs", "run.py", "prompt.txt"]},
                    static_sha256=digest(encoded(entries)), requests={k: digest(raw) for k, raw in requests.items()})
    return entries, requests, manifest


def prepared():
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    for name, expected in manifest["code_sha256"].items():
        pinned(HERE / name, expected)
    entries = json.loads(pinned(HERE / "static.json", manifest["static_sha256"]))
    expected_keys = {k for k, row in entries.items() if row["decision"] == "review"}
    if expected_keys != set(manifest["requests"]) or len(expected_keys) > MAX_TURNS:
        raise ValueError("request scope mismatch")
    packets, _ = cohort()
    bodies = {}
    for k, expected in manifest["requests"].items():
        raw = request(packets[k])
        check_request(raw, expected)
        bodies[k] = raw
    return manifest, bodies


def dispatch(first):
    import httpx
    from dotenv import load_dotenv
    sys.path.insert(0, str(HERE.parent / "200-taint-orphan-recovery"))
    from recovery import submit
    manifest, bodies = prepared()
    load_dotenv(ROOT / ".env")
    with httpx.Client(timeout=httpx.Timeout(360, connect=20), follow_redirects=False) as client:
        def send(k):
            raw = bodies[k]
            check_request(raw, manifest["requests"][k])
            attempt = submit(raw, HERE / "receipts", client, lambda: os.getenv("OPENAI_API_KEY"))
            state = attempt["state"]
            if state == "received":
                state = json.loads(attempt["raw_response"]).get("status")
            print(k, state, attempt.get("http_status", ""), flush=True)
            return state
        keys = list(bodies)
        # Check the first exact request before incurring any remaining cost.
        if send(keys[0]) != "completed":
            raise SystemExit("first frozen request did not complete")
        if not first:
            with ThreadPoolExecutor(max_workers=4) as pool:
                states = list(pool.map(send, keys[1:]))
            if any(s != "completed" for s in states):
                raise SystemExit("some reviews did not complete; inspect receipts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "verify", "run"])
    parser.add_argument("--first", action="store_true")
    args = parser.parse_args()
    if args.action == "run":
        dispatch(args.first)
    else:
        entries, requests, manifest = generate()
        for name, raw in [("static.json", encoded(entries)), ("manifest.json", encoded(manifest))]:
            if args.action == "prepare":
                freeze(HERE / name, raw)
            else:
                pinned(HERE / name, digest(raw))
        prepared()
        print(len(entries), "entries,", len(requests), "reviews")
