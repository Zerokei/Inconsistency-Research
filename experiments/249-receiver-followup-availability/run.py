"""Rebuild the static candidate, replay the bound normal route, and review with the revised instruction."""
import argparse
import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BASE = EXP / "243-receiver-registry-role-evidence"
sys.path[:0] = [str(EXP / "242-receiver-interface-copies"), str(EXP / "200-taint-orphan-recovery")]
from pilot import freeze, read, sha, stage, taint, taint_budget, wire
import recovery


def review_request(packet):
    request = json.loads(wire(packet))
    marker = "按给定 schema 返回各项效果"
    prefix, suffix = request["instructions"].split(marker)
    rule = (HERE / "followup-rule.txt").read_text().strip()
    request["instructions"] = prefix + rule + "\n\n" + marker + suffix
    return taint_budget.prepare_request(taint.transport.encode(request))


def prepare(action):
    baseline = read(BASE / "manifest.json")
    target = baseline["targets"]["109"]
    cached = BASE / "packets/109.json"
    assert sha(cached.read_bytes()) == target["packet_sha256"]
    assert sha(gzip.decompress((BASE / baseline["registry_snapshot"]).read_bytes())) == baseline["registry_sha256"]
    result = json.loads(subprocess.check_output([
        "node", BASE / "project.cjs", target["project"], target["receiver"], target["signature"]
    ]))
    assert result == read(cached) and result["stage"] == "review"
    packet = result["packet"]
    raw, route = stage.inspect_packet(packet, BASE / "decider")
    assert sha(raw) == target["decider_sha256"] and route["status"] == "answered"
    assert sha(wire(packet)) == target["taint_sha256"]
    decider_file = BASE / "decider" / (packet["id"] + ".json")
    assert sha(decider_file.read_bytes()) == read(BASE / "adjudications.json")["109"]["decider_receipt_sha256"]
    body = review_request(packet)
    spec = dict(experiment=249, baseline=243, family="跨合约来源授权",
                family_record="../../misc/planning/detector-families.md#receiver-recall-priority",
                question="通用终审规则能否从相同源码证据确认独立进入导致的后续合法操作失败？",
                selection="单个已知开发目标 mimo-m6/M-06 (#109)，不含边界案例。源码、证据包和模型沿用 243。",
                criterion="须经正常分流且得到有效 confirmed，定位同一入口、漏掉上游配套动作及由其导致的具体合法功能失败。另记是否直接验证原报告点名的操作。",
                registry_version=baseline["registry_version"], registry_sha256=baseline["registry_sha256"],
                inventory=baseline["source_inventory"], inventory_sha256=baseline["file_sha256"]["119-source-authorization-workload/inventory.json"],
                baseline_manifest_sha256=sha((BASE / "manifest.json").read_bytes()),
                target=target, static_stage=result["stage"], decider_route=route["route"],
                decider_receipt_sha256=sha(decider_file.read_bytes()), models=baseline["models"],
                budget=dict(new_decider=0, new_taint_max=1, diagnostic=0),
                rule_sha256=sha((HERE / "followup-rule.txt").read_bytes()), request_sha256=sha(body))
    if action == "freeze":
        freeze(HERE / "manifest.json", spec)
    assert read(HERE / "manifest.json") == spec
    taint_budget.check_request(body, spec["request_sha256"])
    return packet, route, body


def main(action):
    packet, route, body = prepare(action)
    print("static=review", "decider=" + route["choice"], "route=" + route["route"], flush=True)
    if action == "freeze" or route["route"] != "taint":
        return
    directory = HERE / "receipts"
    if action == "submit":
        recovery.MAX_ATTEMPTS = 1
        load_dotenv(EXP.parent / ".env")
        with httpx.Client(timeout=httpx.Timeout(360, connect=20), follow_redirects=False) as client:
            attempt = recovery.submit(body, directory, client, lambda: os.getenv("OPENAI_API_KEY"))
        print("state=" + attempt["state"])
        if attempt["state"] != "received":
            raise SystemExit(1)
    journal = read(directory / (sha(body) + "-taint.json"))
    assert journal["request_sha256"] == sha(body)
    attempt, = journal["attempts"]
    assert attempt["state"] == "received"
    response = json.loads(attempt["raw_response"])
    assert response["status"] == "completed", response.get("incomplete_details")
    answer, = [c["text"] for item in response["output"] for c in item.get("content", []) if c["type"] == "output_text"]
    validated = taint.validate_answer(packet, json.loads(answer))
    print(json.dumps(validated, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "submit", "verify"))
    main(parser.parse_args().action)
