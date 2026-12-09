from importlib import import_module

import pytest

reader = import_module("experiments.71-forwarding-census.v3.flows")
v1_tests = import_module("experiments.71-forwarding-census.test_flows")


@pytest.mark.parametrize("name", sorted(k for k in vars(v1_tests) if k.startswith("test_")))
def test_existing_source_shapes(monkeypatch, name):
    monkeypatch.setattr(v1_tests, "analyze_source", reader.analyze_source)
    getattr(v1_tests, name)()


def test_different_callers_of_one_terminal_keep_both_ordered_chains():
    source = """
contract Example {
    function submit(address box, bytes calldata content, uint fee, bool flag) external {
        if (flag) { post(box, content, fee); }
        else { relay(box, content); }
    }
    function relay(address box, bytes memory content) internal { post(box, content, 0); }
    function post(address box, bytes memory content, uint fee) internal { box.call{value:fee}(content); }
}
"""
    rows = reader.analyze_source(source)
    assert [tuple(f["line"] for f in r["call_path"]) for r in rows] == [(4, 8), (5, 7, 8)]
    assert all(r["selector"]["source_parameters"] == [{"index": 1, "name": "content", "path": ""}] for r in rows)


def test_same_state_is_reused_and_all_predecessors_can_be_measured():
    source = """
contract Example {
    function submit(address box, bytes calldata content, bool flag) external {
        if (flag) { post(box, content); } else { post(box, content); }
    }
    function post(address box, bytes memory content) internal { box.call(content); }
}
"""
    first = source.index("post(box")
    second = source.index("post(box", first + 1)
    primary, = reader.analyze_source(source)
    assert primary["call_path"][0]["start_offset"] == first
    rows = reader.analyze_source(source, all_incoming=True)
    assert [r["call_path"][0]["start_offset"] for r in rows] == [first, second]
    assert len({r["call"]["start_offset"] for r in rows}) == 1


def test_same_line_distinct_computed_paths_survive_result_grouping():
    source = """
contract Example {
    function submit(address box, bytes calldata content, uint a, uint b, bool flag) external {
        if (flag) { send(box, content, a); } else { send(box, content, b); }
    }
    function send(address box, bytes memory content, uint n) internal { box.call(content); }
}
"""
    rows = reader.analyze_source(source)
    assert [r["call_path"][0]["start_offset"] for r in rows] == [
        source.index("send(box, content, a)"), source.index("send(box, content, b)")]


def test_distinct_bindings_stay_paired_with_their_own_call_sites():
    source = """
contract Example {
    function submit(address a, bytes calldata x, address b, bytes calldata y, bool flag) external {
        if (flag) { relay(a, x); } else { relay(b, y); }
    }
    function relay(address box, bytes memory content) internal { post(box, content); }
    function post(address box, bytes memory content) internal { box.call(content); }
}
"""
    observed = [(r["call_path"][0]["start_offset"], r["target_sources"], r["selector"]["source_parameters"])
                for r in reader.analyze_source(source)]
    assert observed == [
        (source.index("relay(a, x)"), [{"index": 0, "name": "a", "path": ""}], [{"index": 1, "name": "x", "path": ""}]),
        (source.index("relay(b, y)"), [{"index": 2, "name": "b", "path": ""}], [{"index": 3, "name": "y", "path": ""}]),
    ]


def test_shared_state_has_no_repeated_cycle_in_its_evidence():
    source = """
contract Example {
    function submit(address box, bytes calldata content) external { first(box, content); }
    function first(address box, bytes memory content) internal { second(box, content); }
    function second(address box, bytes memory content) internal {
        if (content.length == 0) { first(box, content); } else { box.call(content); }
    }
}
"""
    row, = reader.analyze_source(source)
    assert [f["function"].split("(")[0] for f in row["call_path"]] == ["submit", "first", "second"]


def test_reconstructed_paths_obey_original_depth_even_with_a_shortcut():
    # Two long alternatives reach the same state as the one-hop shortcut.
    def helper(number, child):
        return f"function leg{number}(address a, bytes memory p) internal {{ {child}(a,p); }}"

    helpers = [helper(i, f"leg{i+1}" if i < 15 else "deliver") for i in range(1, 16)]
    source = """
        contract Example {
            function submit(address a, bytes calldata p) external { deliver(a,p); leg1(a,p); leg0(a,p); }
            function deliver(address a, bytes memory p) internal { a.call(p); }
        """ + helper(0, "leg1") + "\n".join(helpers) + "}"
    rows = reader.analyze_source(source, all_incoming=True)
    assert sorted(len(r["call_path"]) - 1 for r in rows) == [1, reader.MAX_HOPS]
