from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile


EXP = Path(__file__).resolve().parents[1]
SERVER = EXP / "tools/mcp_server.py"
QUERY = EXP / "tools/query_ir.py"


def project_root() -> Path:
    index = json.loads((EXP / "results/input-index-v1.json").read_text(encoding="utf-8"))
    prepared = Path(__file__).resolve().parents[3] / index["projects"][0]["prepared_ir"]["path"]
    return prepared.parents[1]


def exchange(arm: str, messages: list[dict]) -> tuple[list[dict], list[dict]]:
    with tempfile.TemporaryDirectory() as temp:
        audit = Path(temp) / "audit.jsonl"
        completed = subprocess.run(
            [
                sys.executable,
                str(SERVER),
                "--workspace",
                str(project_root()),
                "--arm",
                arm,
                "--audit-log",
                str(audit),
                "--query-tool",
                str(QUERY),
            ],
            input="".join(json.dumps(message) + "\n" for message in messages),
            capture_output=True,
            text=True,
            check=True,
        )
        responses = [json.loads(line) for line in completed.stdout.splitlines() if line]
        audits = [json.loads(line) for line in audit.read_text(encoding="utf-8").splitlines()] if audit.exists() else []
        return responses, audits


def initialization() -> list[dict]:
    return [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
    ]


def test_source_arm_lists_only_source_tools_and_rejects_unknown_source() -> None:
    messages = initialization() + [
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_sources", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "read_source", "arguments": {"source": "S999", "start": 1, "end": 2}}},
    ]
    responses, audits = exchange("S", messages)
    names = {tool["name"] for tool in responses[1]["result"]["tools"]}
    assert names == {"list_sources", "search_source", "read_source"}
    assert not responses[2]["result"]["isError"]
    assert responses[3]["result"]["isError"]
    assert [item["tool"] for item in audits] == ["list_sources", "read_source"]


def test_hybrid_arm_exposes_ir_and_executes_real_query() -> None:
    messages = initialization() + [
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "ir_overview", "arguments": {"limit": 2}}},
    ]
    responses, audits = exchange("H", messages)
    names = {tool["name"] for tool in responses[1]["result"]["tools"]}
    assert {"list_sources", "ir_overview", "ir_trace", "ir_compare"} <= names
    assert not responses[2]["result"]["isError"]
    value = json.loads(responses[2]["result"]["content"][0]["text"])
    assert value["schema_version"] == "authorization-program-ir-v4"
    assert audits[0]["tool"] == "ir_overview"
    assert audits[0]["result_bytes"] > 0

