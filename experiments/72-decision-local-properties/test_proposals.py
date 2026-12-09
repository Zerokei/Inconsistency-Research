"""Regression checks for bounded, source-anchored property proposals."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FLOWS = HERE.parent / "71-forwarding-census"
sys.path.insert(0, str(FLOWS))
sys.path.insert(0, str(HERE))

from flows import parse
from proposals import propose


def _bounds(source, name):
    functions = [
        function
        for contract in parse(source)["contracts"]
        for function in contract["functions"]
        if function.get("name") == name
    ]
    assert len(functions) == 1
    return functions[0]["start_line"], functions[0]["end_line"]


def test_prefix_pair_uses_same_complete_if_else_and_nonleaking_options():
    source = """contract Dispatcher {
    function forward(address target, bool rawMode, bytes calldata raw, bytes4 selector, bytes calldata args) external {
        bytes memory input;
        if (rawMode) {
            input = raw;
        } else {
            input = abi.encodePacked(selector, args);
        }
        (bool ok,) = target.call(input);
        require(ok);
    }
}"""
    start, end = _bounds(source, "forward")
    observed = next(i for i, line in enumerate(source.splitlines(), 1) if "target.call" in line)
    rows = propose(source, start, end, observed, "prefix")
    assert len(rows) == 2
    assert rows[0]["source"] == rows[1]["source"]
    assert rows[0]["choices"] == rows[1]["choices"]
    assert all("L" in row["question"] for row in rows)
    assert "if (rawMode)" in "\n".join(rows[0]["source"])
    assert "input = raw;" in "\n".join(rows[0]["source"])
    assert "input = abi.encodePacked(selector, args);" in "\n".join(rows[0]["source"])
    for row in rows:
        assert "证据不足" in row["choices"]
        assert set(row["anchors"]) == set(row["choices"])
        assert row["anchors"]["证据不足"] == []
        assert all(1 <= line <= len(row["source"]) for refs in row["anchors"].values() for line in refs)
    sibling_answer = next(choice for choice in rows[0]["choices"] if "selector" in choice)
    assert rows[0]["anchors"][sibling_answer] == []


def test_binding_tuple_items_reach_helper_arguments_as_distinct_options():
    source = """contract Router {
    function consume(address base, address quote, bytes memory callData) internal {}
    function route(bytes calldata encoded) external {
        (address base, address quote, bytes memory callData) = abi.decode(encoded, (address, address, bytes));
        consume(base, quote, callData);
    }
}"""
    start, end = _bounds(source, "route")
    observed = next(i for i, line in enumerate(source.splitlines(), 1) if "consume(base" in line)
    rows = propose(source, start, end, observed, "binding")
    assert len(rows) == 3
    assert all(any("abi.decode" in choice for choice in row["choices"]) for row in rows)
    assert all("证据不足" in row["choices"] for row in rows)
    assert all("L" in row["question"] for row in rows)


def test_binding_distinguishes_lookup_result_from_lookup_inputs():
    source = """interface IFactory {
    function getPool(address base, address quote) external view returns (address);
}
contract Router {
    IFactory factory;
    function route(address base, address quote, bytes calldata data) external {
        address target = factory.getPool(base, quote);
        (bool ok,) = target.call(data);
        require(ok);
    }
}"""
    start, end = _bounds(source, "route")
    observed = next(i for i, line in enumerate(source.splitlines(), 1) if "target.call" in line)
    rows = propose(source, start, end, observed, "binding")
    assert len(rows) == 1
    row = rows[0]
    assert any("getPool(base,quote) 的返回值" in choice for choice in row["choices"])
    assert any("base" in choice for choice in row["choices"])
    assert any("quote" in choice for choice in row["choices"])
    assert row["property"] == "普通 CALL 目标值 target"
    correct = next(choice for choice in row["choices"] if "getPool" in choice)
    assert row["anchors"][correct]
    assert row["anchors"]["证据不足"] == []


def test_unsupported_or_future_assignment_does_not_produce_binding_task():
    source = """contract Router {
    function route(address target, bytes calldata data) external {
        target.call(data);
        target = resolve();
    }
    function resolve() internal returns (address) { return address(1); }
}"""
    start, end = _bounds(source, "route")
    observed = next(i for i, line in enumerate(source.splitlines(), 1) if "target.call" in line)
    assert propose(source, start, end, observed, "binding") == []
    assert propose(source, start, end, observed, "other") == []
