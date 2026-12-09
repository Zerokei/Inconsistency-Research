from hashlib import sha256
from importlib import import_module
from pathlib import Path
import sys

import pytest


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
m = import_module("experiments.71-forwarding-census.v5.selectors")


def build(named):
    sources = [m.abi.Source(sha256(body.encode()).hexdigest(), body) for body in named.values()]
    return m.Analysis(sources, {src.sha: [name] for name, src in zip(named, sources)}), sources[0]


def check(analysis, src, entry):
    function = next(f for f in src.unit.functions if f["fn"]["name"] == entry)
    site, = [x for x in function["calls"] if x["kind"] == "call"]
    return analysis.prove_call(src.sha, function["declaration"], function["fn"]["signature"], site["start_offset"])


def snippet(body):
    return build({"Main.sol": """
        pragma solidity ^0.8.20;
        interface Receiver { function notify(uint value) external; }
        contract Example {
        """ + body + "}"})


def text(src, ref):
    return src.text[ref.start_offset:ref.end_offset]


def test_cast_address_has_distinct_receiver_selector_and_argument_spans():
    analysis, src = snippet("""
        function send(address recipient, address typedAs, uint value) external {
            recipient.call(abi.encodeWithSelector(Receiver(typedAs).notify.selector, value));
        }
    """)
    proof = check(analysis, src, "send")
    assert proof.prefix.value == "notify(uint256)"
    encoding, = proof.prefix.encodings
    assert text(src, proof.receiver) == "recipient"
    assert text(src, encoding.selector) == "Receiver(typedAs).notify.selector"
    assert tuple(text(src, p) for p in encoding.arguments) == ("value",)


def test_encode_call_through_two_immutable_locals_and_a_private_parameter():
    analysis, src = snippet("""
        error Bad(address service);
        function send(Receiver service, address recipient, uint value) external {
            bytes memory payload = abi.encodeCall(service.notify, (value));
            bytes memory alias_ = payload;
            forward(recipient, alias_);
        }
        function forward(address recipient, bytes memory payload) private {
            recipient.call(payload);
        }
    """)
    proof = check(analysis, src, "forward")
    assert proof.prefix.value == "notify(uint256)"
    assert len(proof.prefix.bindings) == 3


def test_two_direct_encodings_must_agree_at_the_same_private_formal():
    analysis, src = snippet("""
        function send(address recipient, uint value, bool choose) external {
            if (choose) {
                forward(recipient, abi.encodeCall(Receiver.notify, (value)));
            } else {
                forward(recipient, abi.encodeCall(Receiver.notify, (value + 1)));
            }
        }
        function forward(address recipient, bytes memory payload) private {
            recipient.call(payload);
        }
    """)
    proof = check(analysis, src, "forward")
    assert proof.prefix.value == "notify(uint256)"
    assert len(proof.prefix.encodings) == 2


@pytest.mark.parametrize("caller", [
    "forward(recipient, payload);",
    "forward(recipient, abi.encodeWithSignature(\"other(uint256)\", value));",
    "function(address, bytes memory) internal copy = forward; copy(recipient, payload);",
])
def test_a_second_unproved_or_different_caller_prevents_site_level_exclusion(caller):
    analysis, src = snippet("""
        function send(address recipient, uint value) external {
            forward(recipient, abi.encodeWithSignature("notify(uint256)", value));
        }
        function second(address recipient, bytes memory payload, uint value) external {
    """ + caller + """
        }
        function forward(address recipient, bytes memory payload) private {
            recipient.call(payload);
        }
    """)
    assert check(analysis, src, "forward") is None


def test_named_inherited_helper_returns_a_constant_prefix_in_another_source():
    analysis, src = build({
        "Child.abcdef1.sol": """
            pragma solidity ^0.8.20;
            import {Builder as Base} from "./abstract/Builder.sol";
            contract Child is Base {
                function send(address recipient, uint value) external {
                    bytes memory payload = pack(value);
                    recipient.call(payload);
                }
            }
        """,
        "Builder.abcdef1.sol": """
            pragma solidity ^0.8.20;
            interface Receiver { function notify(uint value) external; }
            abstract contract Builder {
                function pack(uint value) internal returns (bytes memory) {
                    return abi.encodeCall(Receiver.notify, (value));
                }
            }
        """,
    })
    result = check(analysis, src, "send")
    assert result.prefix.value == "notify(uint256)"
    assert result.prefix.encodings[0].selector.sha256 != src.sha


def test_constant_selector_alias():
    analysis, src = snippet("""
        function send(address recipient, uint value) external {
            bytes4 selector = Receiver.notify.selector;
            recipient.call(abi.encodeWithSelector(selector, value));
        }
    """)
    assert check(analysis, src, "send").prefix.value == "notify(uint256)"


@pytest.mark.parametrize("payload_code", [
    "recipient.call(abi.encodeWithSelector(chosen, value));",
    "recipient.call(abi.encodeCall(callback, (value)));",
    "recipient.call(dynamicData);",
    "bytes memory p = fixedData(value); recipient.call(p);",
    """bytes memory p = abi.encodeWithSignature("notify(uint256)", value);
       if (value > 0) p = dynamicData;
       recipient.call(p);""",
    """bytes memory p = abi.encodeWithSignature("notify(uint256)", value);
       bytes memory separate = p;
       p[0] = 0x00;
       recipient.call(separate);""",
    """bytes memory p = abi.encodeWithSignature("notify(uint256)", value);
       for (uint i = 0; i < value; i++) {
           recipient.call(p);
           p = dynamicData;
       }""",
])
def test_variable_or_unresolved_prefixes_are_retained(payload_code):
    analysis, src = snippet("""
        function send(address recipient, uint value, bytes4 chosen, bytes calldata dynamicData,
                      function(uint256) external callback) external {
            """ + payload_code + """
        }
        function fixedData(uint value) internal virtual returns (bytes memory) {
            return abi.encodeWithSignature("notify(uint256)", value);
        }
    """)
    assert check(analysis, src, "send") is None
