from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/query_ir.py"


def fixture(tmp_path: Path) -> tuple[Path, Path]:
    ir = {
        "schema_version": "authorization-program-ir-v4",
        "task_id": "reg-001",
        "sources": [{"id": "S1", "source_id": "src-1", "sha256": "0" * 64, "line_count": 4}],
        "states": [{"name": "owner", "source_ref": "S1:L1"}],
        "frames": [
            {
                "id": "fn-entry",
                "name": "A.run(address)",
                "contract": "A",
                "visibility": "external",
                "external_entry": True,
                "source_ref": "S1:L1-L2",
                "modifiers": [],
                "modifier_applications": [],
                "records": [
                    {"kind": "CHECK", "condition": "msg.sender == owner", "source_ref": "S1:L1", "principal_refs": ["msg.sender", "owner"]},
                    {"kind": "CALL", "target": "A.apply(address)", "static_target_candidates": ["A.apply(address)"], "bindings": [{"position": 0, "actual": "user"}], "source_ref": "S1:L2", "principal_refs": ["user"]},
                ],
                "state_reads": ["owner"],
                "state_writes": [],
            },
            {
                "id": "fn-apply",
                "name": "A.apply(address)",
                "contract": "A",
                "visibility": "internal",
                "external_entry": False,
                "source_ref": "S1:L3-L4",
                "modifiers": [],
                "modifier_applications": [],
                "records": [
                    {"kind": "WRITE", "target": "balances[user]", "statement": "balances[user] = 1", "source_ref": "S1:L4", "principal_refs": ["user"]}
                ],
                "state_reads": [],
                "state_writes": ["balances"],
            },
        ],
        "relations": {"external_entries": [], "modifier_consumers": [], "call_consumers": [], "state_writers": [], "evidence_ceilings": [], "frame_equivalence_groups": []},
        "provenance": {},
        "metrics": {"frame_count": 2},
    }
    ir_path = tmp_path / "ir.json"
    ir_path.write_text(json.dumps(ir), encoding="utf-8")
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "S1.sol").write_text("line1\nline2\nline3\nline4\n", encoding="utf-8")
    return ir_path, sources


def run_query(ir: Path, sources: Path, *args: str) -> dict:
    completed = subprocess.run(
        [sys.executable, str(TOOL), "--ir", str(ir), "--sources-root", str(sources), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(completed.stdout)


def test_search_and_full_page(tmp_path: Path) -> None:
    ir, sources = fixture(tmp_path)
    result = run_query(ir, sources, "search", "--text", "msg.sender", "--kind", "CHECK", "--limit", "0")
    assert result["page"] == {"returned": 1, "total": 1, "truncated": False, "request_all_hint": None}
    assert result["matches"][0]["frame_name"] == "A.run(address)"


def test_trace_uses_static_call_target(tmp_path: Path) -> None:
    ir, sources = fixture(tmp_path)
    result = run_query(ir, sources, "trace", "--from", "A.run(address)", "--to", "A.apply(address)")
    assert result["paths"] == [["A.run(address)", "A.apply(address)"]]


def test_source_window_is_line_numbered(tmp_path: Path) -> None:
    ir, sources = fixture(tmp_path)
    result = run_query(ir, sources, "source", "--source", "S1", "--start", "2", "--end", "3")
    assert result["lines"] == [{"line": 2, "text": "line2"}, {"line": 3, "text": "line3"}]


def test_query_tool_contains_no_dataset_oracle_dependency() -> None:
    text = TOOL.read_text(encoding="utf-8")
    assert "evaluation/oracle" not in text
    assert "datasets/test_cases" not in text
    assert "finding_id" not in text

