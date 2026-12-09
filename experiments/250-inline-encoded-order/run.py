"""Build or verify the single archived E2 request; submit only frozen bytes."""
import argparse
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys

import httpx
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
EXP, ROOT = HERE.parent, HERE.parents[1]
sys.path.insert(0, str(EXP / "238-economic-taint-budget-replay"))
import replay
from replay import bind, digest, encode, freeze, read, taint_budget
from source_target_scope import require_scope_coverage
import recovery

ORDER = EXP / "223-order-ir-shared-taint"
BOUND = EXP / "225-bound-authorization-taint"
load = replay.regression.load


def node(*args, packet=None):
    return json.loads(subprocess.check_output(["node", HERE / "source.cjs", *args], cwd=ROOT,
                                              input=encode(packet) if packet is not None else None))


def build(manifest):
    raw = gzip.decompress((ROOT / manifest["registry"]).read_bytes())
    bind(digest(raw) == manifest["registry_sha256"], "registry bytes")
    registry = json.loads(raw)
    bind(registry["registry_version"] == manifest["registry_version"], "registry version")
    row, = [r for r in read(ORDER / "order-cohort.json") if r["case_id"] == manifest["case"] and
            r["host"] == manifest["host"] and r["function"] == manifest["entry"] and r["line"] == manifest["line"]]
    case, = [r for r in registry["cases"] if r["case_id"] == row["case_id"]]
    file, = [f for f in case["source_files"] if f["path"] == row["source"] == manifest["source"]]
    source = (ROOT / file["path"]).read_bytes()
    bind(row["source"].startswith("datasets/test_cases/") and
         digest(source) == file["sha256"] == row["sha256"] == manifest["source_sha256"], "registered source")
    scope = require_scope_coverage(source, file.get("target_scope")) or {}
    bind(all(row["host"] not in s["contracts"] and not s["start_line"] <= row["line"] <= s["end_line"]
             for s in scope.get("dependency_only_sections", [])), "production entry")
    order = load(ORDER / "prepare.py", "e2_order_builder")
    obligations = load(BOUND / "batch.py", "e2_obligations")
    functions = read(order.PREVIOUS / "static.json")["catalog"][row["sha256"]]["functions"]
    analyses = node()
    comparisons = {}
    for arm in ("original", "extended"):
        static, packet = order.order_packet(row, {"state":"compiled", "compiler":manifest["compiler"],
                                                   "ir":analyses[arm]}, functions)
        comparisons[arm] = static
    effect, = comparisons["extended"]["candidates"]
    bind(not comparisons["original"]["candidates"] and effect["source"]["start_line"] == 141, "target effect")
    expected = dict(payer="from", operator="address(this)", asset="path[0].underlying()", receiver="path[0]", amount="amountIn")
    bind(all(effect["roles"][k]["text"] == v for k, v in expected.items()), "role binding")
    evidence, = [e for e in analyses["extended"]["effects"] if e["id"] == effect["effect"]]
    comparisons["proof"] = {k:evidence[k] for k in ("selector", "encoding_evidence", "token_family_basis",
                                                     "token_family_evidence", "calldata_layout_verified")}
    question = (BOUND / "question.txt").read_bytes()
    config = read(EXP / "234-economic-taint-regression/manifest.json")
    prompt = (ROOT / manifest["prompt"]).read_bytes()
    bind(digest(prompt) == manifest["prompt_sha256"] == config["prompt_sha256"] and
         digest(question) == config["question_sha256"], "released prompt and question")
    request_packet = dict(question=question.decode().strip(), obligations=[obligations.obligation(effect)], **packet)
    request_packet = node("bind", packet=request_packet)
    wire = taint_budget.prepare_request(replay.original_body(request_packet, prompt.decode(), config,
                                                            taint_budget.MAX_OUTPUT_TOKENS))
    request = json.loads(wire)
    for key in ("model", "tools", "store", "max_output_tokens"):
        bind(request[key] == manifest[key], "settings " + key)
    bind(request["reasoning"]["effort"] == manifest["effort"], "effort")
    files = [HERE / "manifest.json", HERE / "source.cjs", HERE / "encoded-pull.cjs", HERE / "run.py",
             ORDER / "prepare.py", BOUND / "batch.py", EXP / "224-encoded-payment-ir/encoded-pull.cjs",
             EXP / "_shared/src/detection/function_declarations.cjs",
             order.PREVIOUS / "static.json", ORDER / "order-cohort.json"]
    pins = dict(request_sha256=digest(wire), question_sha256=digest(question), static_sha256=digest(encode(comparisons)),
                files={str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in files})
    return {"static.json":encode(comparisons), "request.json":wire, "pins.json":encode(pins)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["freeze", "check", "run", "inspect"])
    mode = parser.parse_args().mode
    manifest = read(HERE / "manifest.json")
    if mode in {"freeze", "check"}:
        for name, data in build(manifest).items():
            if mode == "freeze":
                freeze(HERE / name, data)
            bind((HERE / name).read_bytes() == data, name)
        print("Verified frozen input, prior and extended static candidates, and unchanged E2 review template.")
        return
    wire = (HERE / "request.json").read_bytes()
    taint_budget.check_request(wire, read(HERE / "pins.json")["request_sha256"])
    if mode == "inspect":
        replay.HERE = HERE
        packet = json.loads(json.loads(wire)["input"])
        print(encode(replay.inspect({"entry":wire}, {"entry":packet})).decode())
        return
    load_dotenv(ROOT / ".env")
    recovery.MAX_ATTEMPTS = manifest["max_physical_requests"]
    with httpx.Client(timeout=httpx.Timeout(360, connect=20), follow_redirects=False) as client:
        attempt = recovery.submit(wire, HERE / "receipts", client, lambda: os.getenv("OPENAI_API_KEY"))
    print({k: attempt.get(k) for k in ("state", "http_status", "error")})
    if attempt["state"] != "received":
        sys.exit(1)


if __name__ == "__main__":
    main()
