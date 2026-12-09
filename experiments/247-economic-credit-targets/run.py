"""Freeze, check and submit one archived, registered E3 entry at a time."""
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
EXP = HERE.parent
ROOT = EXP.parent
sys.path.insert(0, str(EXP / "238-economic-taint-budget-replay"))
import replay as baseline
from replay import bind, digest, encode, freeze, read, taint_budget

credit = baseline.regression.load(EXP / "227-credit-obligation-taint/batch.py", "credit_builder")
from recovery import submit
import recovery
from source_target_scope import require_scope_coverage

SELECTION = {
    "35": ("BGeoToken", "mint"),
    "168": ("Vault", "mintYieldFee"),
    "11": ("TSURUWrapper", "onERC1155Received"),
}


def node(script, request):
    raw = subprocess.check_output(["node", script], input=encode(request), cwd=ROOT)
    return json.loads(raw)


def build(root_id, *, revised=False):
    scope = read(EXP / "245-uncovered-economic-authorization/manifest.json")
    release_path = ROOT / scope["baseline"]
    bind(digest(release_path.read_bytes()) == scope["baseline_sha256"], "release identity")
    release = read(release_path)
    registry = gzip.decompress((ROOT / scope["registry_snapshot"]).read_bytes())
    bind(digest(registry) == scope["registry_sha256"], "registry identity")
    sample, = [s for s in scope["samples"] if s["id"] == root_id]
    finding, = sample["findings"]
    case, = [c for c in json.loads(registry)["cases"] if c["case_id"] == finding["case"]]
    host, function = SELECTION[root_id]
    catalog = scope["static_replay"]
    catalog_path = ROOT / catalog["unit_catalog"]
    bind(digest(catalog_path.read_bytes()) == catalog["unit_catalog_sha256"], "unit catalog")
    unit, = [u for u in read(catalog_path) if host in u["production"] and
             u["path"] in {f["path"] for f in case["source_files"]}]
    source = (ROOT / unit["path"]).read_bytes()
    record, = [f for f in case["source_files"] if f["path"] == unit["path"]]
    bind(record["sha256"] == unit["sha"] == digest(source), "registered source")
    bind(unit["target_scope"] == record.get("target_scope"), "registered target scope")
    scope_info = require_scope_coverage(source, unit["target_scope"]) or {}
    bind(all(host not in s["contracts"] for s in scope_info.get("dependency_only_sections", [])), "production host")
    selector = HERE / "detector.cjs"
    if root_id == "35" and not revised:
        selector = EXP / "215-entitlement-credit/detector.cjs"
        bind(digest(selector.read_bytes()) == release["components"]["215-entitlement-credit/detector.cjs"], "released selector")
    inputs = {k: unit[k] for k in ("project", "path", "sha", "version", "production", "target_scope")}
    result, = node(selector, {"units": [inputs], "contexts": True})
    entry, = [r for r in result["candidates"] if r["host"] == host and r["signature"].split("(")[0] == function]
    references = list(entry["docs"])
    compatible = []
    for effect in entry["effects"]:
        if effect["kind"] not in {"external_issuance", "share_deposit"}:
            continue
        receiver = effect.get("receiver_type", "").removeprefix("contract ")
        for impl in result["implementations"].get(effect["signature"], []):
            if receiver in unit["production"] and receiver != impl["host"]:
                continue
            compatible.append(dict(at=effect["line"], host=impl["host"], documents=impl["docs"]))
            references.extend(impl["docs"])
    remaining = 32000
    docs, omitted = {}, []
    for ref in dict.fromkeys(references):
        fragment = result["fragments"][ref]
        if len(fragment["code"]) <= remaining:
            docs[ref] = fragment
            remaining -= len(fragment["code"])
        else:
            omitted.append(ref)
    effects = credit.candidates({"effects": entry["effects"], "host": host})
    question = (EXP / "227-credit-obligation-taint/question.txt").read_bytes()
    prompt = (EXP / "233-compiler-authoritative-taint/prompt.txt").read_bytes()
    config = read(EXP / "234-economic-taint-regression/manifest.json")
    bind(digest(prompt) == config["prompt_sha256"] and digest(question) == config["question_sha256"], "review prompt")
    file = unit["sha"][:12]
    packet = dict(question=question.decode().strip(), obligations=[credit.obligation(c) for c in effects],
                  observations=dict(entry=[file, entry["line"], entry["signature"]], host=host,
                                    candidates=effects, typed_effects=entry["effects"], calls=entry["links"],
                                    compatible_implementations=compatible, omitted=omitted,
                                    analysis_limits="局部表达式按各自函数的调用帧解释。外部同签名实现仅是可能绑定；赋值和调用意图均须核对实际净效果。"),
                  documents=credit.documents({"documents": docs}, {file: source.decode().splitlines()}))
    packet = node(HERE / "bind.cjs", {"packet": packet, "source": {
        "path": unit["path"], "hash": unit["sha"], "version": unit["version"]}})
    wire = taint_budget.prepare_request(baseline.original_body(packet, prompt.decode(), config, taint_budget.MAX_OUTPUT_TOKENS))
    pin = dict(root=root_id, case=case["case_id"], finding=finding["finding"], host=host,
               entry=entry["signature"], public_entries=result["entries"], candidate_entries=len(result["candidates"]),
               obligations=len(effects), documents=len(docs), omitted=omitted, source=unit["path"],
               source_sha256=unit["sha"], selector_sha256=digest(selector.read_bytes()), prompt_sha256=digest(prompt),
               registry_version=scope["registry_version"], registry=scope["registry_snapshot"], registry_sha256=scope["registry_sha256"],
               request_sha256=digest(wire), packet_sha256=digest(encode(packet)))
    return wire, pin


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["freeze", "check", "run", "inspect"])
    cli.add_argument("case", choices=SELECTION)
    args = cli.parse_args()
    out = HERE / args.case
    if args.mode in {"freeze", "check"}:
        wire, pin = build(args.case)
        if args.mode == "freeze":
            out.mkdir(exist_ok=True)
            freeze(out / "entry.json", encode(pin))
            freeze(out / "request.json", wire)
        bind(read(out / "entry.json") == pin and (out / "request.json").read_bytes() == wire, "frozen request")
        print(json.dumps(pin, ensure_ascii=False))
        return
    wire = (out / "request.json").read_bytes()
    pin = read(out / "entry.json")
    taint_budget.check_request(wire, pin["request_sha256"])
    if args.mode == "run":
        bind(pin["root"] == args.case, "case identity")
        load_dotenv(ROOT / ".env")
        # Exactly one physical POST per frozen case, including transport failures.
        recovery.MAX_ATTEMPTS = 1
        with httpx.Client(timeout=httpx.Timeout(360, connect=20), follow_redirects=False) as client:
            attempt = submit(wire, out / "receipts", client, lambda: os.getenv("OPENAI_API_KEY"))
        print({k: attempt.get(k) for k in ("state", "http_status", "error")})
        if attempt["state"] != "received":
            sys.exit(1)
    else:
        baseline.HERE = out
        packet = json.loads(json.loads(wire)["input"])
        print(encode(baseline.inspect({args.case: wire}, {args.case: packet})).decode())


if __name__ == "__main__":
    main()
