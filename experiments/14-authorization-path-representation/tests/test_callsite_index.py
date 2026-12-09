from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parents[1]


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_name_resolved_index_surfaces_cross_contract_guard_boundary():
    module = load("ac14_test_callsite", HERE / "tools" / "callsite_index.py")
    source = """contract B { function rotate() public onlyOwner {} }
contract A { B b; function step() external { b.rotate(); } }
"""
    outlines = [{
        "file": "A.sol",
        "callables": [
            {"contract": "B", "kind": "function", "name": "rotate", "visibility": "public", "header_tail": "public onlyOwner", "start_line": 1, "end_line": 1},
            {"contract": "A", "kind": "function", "name": "step", "visibility": "external", "header_tail": "external", "start_line": 2, "end_line": 2},
        ],
    }]
    result = module.build_index({"A.sol": source}, outlines)
    assert result["row_count"] == 1
    row = result["rows"][0]
    assert row["caller"]["contract"] == "A"
    assert row["receiver_token"] == "b"
    assert row["method"] == "rotate"
    assert row["possible_callees_by_name_only"][0]["header_tail"] == "public onlyOwner"
