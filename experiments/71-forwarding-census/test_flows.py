"""Local shape tests for the source-only selector flow reader."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from flows import analyze_source


def _by_entry(rows):
    return {row["entry"]["signature"].split("(")[0]: row for row in rows}


def test_raw_and_dynamic_selector_flow_through_internal_and_library_helpers():
    source = """
    library Forwarder {
        function through(address target, bytes memory payload) internal {
            target.call(payload);
        }
        function noCall(address target, bytes memory payload) internal { payload; }
    }
    contract Router {
        function raw(address target, bytes calldata payload) external {
            Forwarder.through(target, payload);
        }
        function selected(address target, bytes4 selector, bytes calldata args) external {
            target.call(abi.encodeWithSelector(selector, args));
        }
        function fixed(address target, address receiver, bytes calldata payload) external {
            target.call(abi.encodeWithSelector(0xa9059cbb, receiver, payload));
        }
        function fixedPrefix(address target, bytes calldata payload) external {
            target.call(abi.encodePacked(hex"a9059cbb", payload));
        }
        function onlyName(address target, bytes calldata payload) external {
            Forwarder.noCall(target, payload);
        }
        function delegate(address target, bytes calldata payload) external {
            target.delegatecall(payload);
        }
        function staticCall(address target, bytes calldata payload) external view {
            target.staticcall(payload);
        }
    }
    """
    rows = _by_entry(analyze_source(source))
    assert set(rows) == {"raw", "selected"}
    assert rows["raw"]["selector"]["source_parameters"] == [{"index": 1, "name": "payload", "path": ""}]
    assert rows["raw"]["call"]["declaration"] == "Forwarder"
    assert rows["selected"]["selector"]["source_parameters"] == [{"index": 1, "name": "selector", "path": ""}]


def test_struct_array_payload_and_decoded_selector_retain_entry_provenance():
    source = """
    contract Router {
        struct Instruction { bytes payload; }
        function fromArray(address target, Instruction[] calldata instructions) external {
            target.call(instructions[0].payload);
        }
        function fromDecode(address target, bytes calldata payload) external {
            (bytes4 selector, address receiver) = abi.decode(payload, (bytes4, address));
            target.call(abi.encodeWithSelector(selector, receiver));
        }
        function dynamicSignature(address target, string calldata signature, address receiver) external {
            target.call(abi.encodeWithSignature(signature, receiver));
        }
        function literalSignature(address target, string calldata payload) external {
            target.call(abi.encodeWithSignature("set(bytes)", payload));
        }
    }
    """
    rows = _by_entry(analyze_source(source))
    assert set(rows) == {"fromArray", "fromDecode", "dynamicSignature"}
    assert rows["fromArray"]["selector"]["source_parameters"] == [
        {"index": 1, "name": "instructions", "path": "[*].payload"}
    ]
    assert rows["fromDecode"]["selector"]["source_parameters"] == [
        {"index": 1, "name": "payload", "path": "decode[0]"}
    ]
    assert rows["dynamicSignature"]["selector"]["source_parameters"] == [
        {"index": 1, "name": "signature", "path": ""}
    ]


def test_fixed_selector_with_dynamic_arguments_and_noncall_helpers_are_not_candidates():
    source = """
    library Forwarder {
        function forward(address target, bytes memory input) internal { input; }
        function execute(address target, bytes memory input) internal { target.call(input); }
    }
    interface ICaller { function call(bytes calldata input) external; }
    contract Router {
        function fixed(address target, address receiver, bytes calldata payload) external {
            target.call(abi.encodeWithSelector(0x23b872dd, receiver, address(this), payload));
        }
        function fixedPrefix(address target, bytes calldata payload) external {
            target.call(abi.encodePacked("ABCD", payload));
        }
        function helperOnly(address target, bytes calldata payload) external {
            Forwarder.forward(target, payload);
        }
        function fixedThrough(address target, address receiver, bytes calldata payload) external {
            Forwarder.execute(target, abi.encodeWithSelector(0xa9059cbb, receiver, payload));
        }
        function typed(ICaller target, bytes calldata payload) external {
            target.call(payload);
        }
    }
    """
    assert analyze_source(source) == []


def test_only_ordinary_low_level_call_is_reported():
    source = """
    contract Router {
        function ordinary(address target, bytes calldata payload) external { target.call(payload); }
        function delegated(address target, bytes calldata payload) external { target.delegatecall(payload); }
        function staticRead(address target, bytes calldata payload) external view { target.staticcall(payload); }
    }
    """
    rows = analyze_source(source)
    assert len(rows) == 1
    assert rows[0]["entry"]["signature"].startswith("ordinary(")
    assert rows[0]["call"]["line"] == 3


def test_using_for_extension_dispatches_library_call_with_receiver_binding():
    source = """
    library A {
        function forward(address self, bytes memory data) internal { self.call(data); }
        function fixedForward(address self, bytes memory data, address value) internal { self.call(abi.encodeWithSelector(0x12345678, value, data)); }
    }
    contract C {
        using A for address;
        function dynamic(address t, bytes calldata x) external { t.forward(x); }
        function fixed(address t, bytes calldata x, address v) external { t.fixedForward(x, v); }
    }
    """
    rows = _by_entry(analyze_source(source))
    assert set(rows) == {"dynamic"}
    assert rows["dynamic"]["call"]["declaration"] == "A"
    assert rows["dynamic"]["selector"]["source_parameters"] == [{"index": 1, "name": "x", "path": ""}]


def test_fixed_selector_aliases_are_not_mistaken_for_caller_selected_selectors():
    source = """
    library A {
        function forward(address self, bytes memory data) internal { self.call(data); }
    }
    contract C {
        using A for address;
        function local(address t, bytes calldata x) external {
            bytes memory p = abi.encodeWithSelector(0x12345678, x);
            t.call(p);
        }
        function helper(address t, bytes calldata x) external {
            bytes memory p = abi.encodeWithSelector(0x12345678, x);
            t.forward(p);
        }
        function unnamed(address t, bytes calldata, address v) external {
            t.call(abi.encodeWithSelector(0x12345678, v));
        }
    }
    """
    assert analyze_source(source) == []


def test_struct_member_address_is_recognized_without_field_name_heuristics():
    source = """
    contract C {
        struct Job { address dst; bytes args; }
        function run(Job calldata job) external { job.dst.call(job.args); }
        function typed(address target, bytes calldata payload) external { target.call(payload); }
    }
    """
    rows = _by_entry(analyze_source(source))
    assert set(rows) == {"run", "typed"}
    assert rows["run"]["call"]["target_expr"] == "job.dst"
    assert rows["run"]["target_sources"] == [{"index": 0, "name": "job", "path": "dst"}]
