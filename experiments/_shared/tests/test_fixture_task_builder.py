import hashlib
from copy import deepcopy

import pytest

from src.detection.task_builder import InstanceBindingError, build_fixture_task, select_audit_fixture


def test_fixture_discovery_preserves_distinct_scenarios(tmp_path):
    case = {"directory": "datasets/test_cases/sample"}
    folder = tmp_path / case["directory"] / "description/assets/audit-fixtures"
    assert select_audit_fixture(case, tmp_path) is None
    folder.mkdir(parents=True)
    first = folder / "first.json"
    first.write_text("{}")
    assert select_audit_fixture(case, tmp_path) == first
    (folder / "second.json").write_text("{}")
    with pytest.raises(InstanceBindingError, match="multiple"):
        select_audit_fixture(case, tmp_path)
    assert select_audit_fixture(case, tmp_path, "description/assets/audit-fixtures/first.json") == first


def test_lookup_uses_bound_field_selector_and_compiler_bases(tmp_path):
    case_dir = "datasets/test_cases/fixture-lookup"
    contents = {
        "buggy/Entry.sol": """interface IIndex {
    function pick(address k) external view returns (address);
    function pick(uint k) external view returns (address);
}
contract Gateway {
    IIndex immutable db;
    constructor(IIndex arg) { db = arg; }
    function review(address key) external view returns (address) {
        return lookup(key);
    }
    function lookup(address key) internal view returns (address) {
        return db.pick(key);
    }
    function other(address key) external pure returns (address) {
        return key;
    }
}
""",
        "buggy/Index.sol": """contract Directory {
    function pick(address k) external pure returns (address) { return k; }
    function pick(uint) external pure returns (address) { return address(0); }
}
""",
        "buggy/Meter.sol": """import {Base as Parent} from "./left/Base.sol";
contract Meter is Parent {}
""",
        "buggy/left/Base.sol": """contract Base {
    function units() external pure returns (uint) { return 10; }
}
""",
        "buggy/right/Base.sol": """contract Base {
    function units() external pure returns (uint) { return 999; }
}
""",
    }
    records = []
    for unit, source in contents.items():
        path = tmp_path / case_dir / unit
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("pragma solidity ^0.8.0;\n" + source)
        records.append({"path": f"{case_dir}/{unit}", "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    case = {"directory": case_dir, "case_id": "toy", "source_files": records}
    digest = records[0]["sha256"]
    lines = (tmp_path / records[0]["path"]).read_text().splitlines()
    candidates = [f"{i} {line.strip()}" for i, line in enumerate(lines, 1) if "return" in line]
    def at(text):
        return next(i for i, s in enumerate(lines, 1) if text in s)
    packet = {"observations": {"entry": [digest[:10], at("function review"), "review(address)"]},
              "documents": [{"file": digest[:10], "lines": candidates}]}
    caller, service, meter = ["0x" + x * 40 for x in "123"]
    fixture = {"kind": "synthetic_audit_fixture", "case_id": "toy", "source_unit": "buggy/Entry.sol",
               "source_sha256": digest, "instances": {
                   "first": {"contract": "Gateway", "address": caller, "immutables": {"db": service}},
                   "second": {"contract": "Directory", "source_unit": "buggy/Index.sol", "address": service},
                   "third": {"contract": "Meter", "source_unit": "buggy/Meter.sol", "address": meter}},
               "lookup": {"receiver": service, "signature": "pick(address)", "arguments": [caller], "returns": meter}}

    def build(task, binding):
        return build_fixture_task(task, root=tmp_path, case=case, fixture=binding)

    built, assembly = build(packet, fixture)
    assert assembly["lookup_sites"] == [["buggy/Entry.sol", at("return db.pick")]]
    assert assembly["implementation_contracts"] == [
        ["buggy/Index.sol", "Directory"], ["buggy/Meter.sol", "Meter"], ["buggy/left/Base.sol", "Base"]]
    assert any("return 10;" in s for d in built["documents"] for s in d["lines"])
    assert all("return 999;" not in s for d in built["documents"] for s in d["lines"])
    unrelated = deepcopy(packet)
    unrelated["observations"]["entry"][1] = at("function other")
    assert build(unrelated, fixture)[0] == unrelated
    overload = deepcopy(fixture)
    overload["lookup"]["signature"] = "pick(uint256)"
    assert build(packet, overload)[0] == packet
    absent = deepcopy(fixture)
    absent["lookup"]["returns"] = "0x" + "0"*40
    assert build(packet, absent)[0] == packet
    assert build(packet, None)[0] == packet
