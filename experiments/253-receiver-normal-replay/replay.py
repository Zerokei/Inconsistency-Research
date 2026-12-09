"""Replay the 249 route for two registered entries with exact historical Decider receipts."""
import argparse
import gzip
import json
import os
import runpy
import subprocess
from pathlib import Path

import httpx
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BASE = EXP / "249-receiver-followup-availability"
protocol = runpy.run_path(str(BASE / "run.py"))
read, sha, freeze = (protocol[key] for key in ("read", "sha", "freeze"))
TARGETS = {
    "80": ("decent", "DecentEthRouter", "bridgeWithPayload(uint16,address,uint256,bool,uint64,bytes)",
           "decent-bridge-m2/M-02", "129-post-builder-decider/online-v1"),
    "144": ("vader", "Pools", "removeLiquidity(address,address,uint256)",
            "vader-m1/M-01", "133-receiver-evidence-sufficiency"),
}


def prepare(create):
    base = read(BASE / "manifest.json")
    static = protocol["BASE"]
    protocol_manifest = read(static / "manifest.json")
    assert sha((static / "manifest.json").read_bytes()) == base["baseline_manifest_sha256"]
    assert sha((BASE / "followup-rule.txt").read_bytes()) == base["rule_sha256"]
    snapshot = static / protocol_manifest["registry_snapshot"]
    assert sha(gzip.decompress(snapshot.read_bytes())) == base["registry_sha256"]
    assert sha((static / base["inventory"]).read_bytes()) == base["inventory_sha256"]
    targets, jobs = {}, {}
    for number, (project, receiver, signature, finding, origin) in TARGETS.items():
        saved = HERE / "packets" / (number + ".json")
        result = json.loads(subprocess.check_output(["node", static / "project.cjs", project, receiver, signature]))
        assert result == read(saved) and result["stage"] == "review"
        packet = result["packet"]
        directory = EXP / origin
        relative = "receipts/" + packet["id"] + ".json"
        receipt_hash = sha((directory / relative).read_bytes())
        assert receipt_hash == read(directory / "manifest.json")["artifacts_sha256"][relative]
        raw, route = protocol["stage"].inspect_packet(packet, directory / "receipts")
        assert route["status"] == "answered" and route["source"] == "current"
        entry = dict(project=project, receiver=receiver, signature=signature, finding=finding,
                     packet_sha256=sha(saved.read_bytes()), task=packet["id"], static_stage=result["stage"],
                     decider_sha256=sha(raw), decider_receipt=origin + "/" + relative,
                     decider_receipt_sha256=receipt_hash, complete=route["packet_complete"],
                     decider_choice=route["choice"], route=route["route"])
        targets[number] = entry
        if route["route"] == "taint":
            body = protocol["review_request"](packet)
            entry["taint_sha256"] = sha(body)
            jobs[number] = packet, body
    manifest = dict(experiment=252, baseline=249, registry_version=base["registry_version"],
                    registry_sha256=base["registry_sha256"], inventory_sha256=base["inventory_sha256"],
                    baseline_manifest_sha256=sha((BASE / "manifest.json").read_bytes()),
                    prompt_extension_sha256=base["rule_sha256"], models=base["models"], targets=targets,
                    selection="两个已知开发案例，按稳定 finding 身份各计一次。GT 仅供选样及事后评估。",
                    criterion="仅计正常路由下有效 confirmed 且匹配原报告的业务义务与绕过效果；其他效果另记。",
                    question="249 正常分流能否放行两案及确认各自的 GT？", budget=dict(new_decider=0,new_taint_max=len(jobs),forced=0))
    if create:
        freeze(HERE / "manifest.json", manifest)
    assert read(HERE / "manifest.json") == manifest
    return targets, jobs


def main(action):
    targets, jobs = prepare(action == "freeze")
    print(json.dumps({n: (t["decider_choice"], t["route"]) for n, t in targets.items()}), flush=True)
    if action == "freeze":
        return
    for number, (packet, body) in jobs.items():
        digest = targets[number]["taint_sha256"]
        protocol["taint_budget"].check_request(body, digest)
        directory = HERE / "receipts"
        if action == "submit":
            load_dotenv(EXP.parent / ".env")
            recovery = protocol["recovery"]
            recovery.MAX_ATTEMPTS = 1
            with httpx.Client(timeout=httpx.Timeout(360, connect=20), follow_redirects=False) as client:
                attempt = recovery.submit(body, directory, client, lambda: os.getenv("OPENAI_API_KEY"))
            print(number, attempt["state"], flush=True)
        journal = read(directory / (digest + "-taint.json"))
        attempt, = journal["attempts"]
        assert journal["request_sha256"] == digest and attempt["state"] == "received"
        response = json.loads(attempt["raw_response"])
        assert response["status"] == "completed", response.get("incomplete_details")
        answer, = [c["text"] for item in response["output"] for c in item.get("content", []) if c["type"] == "output_text"]
        validated = protocol["taint"].validate_answer(packet, json.loads(answer))
        print(json.dumps(validated, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "submit", "verify"))
    main(parser.parse_args().action)
