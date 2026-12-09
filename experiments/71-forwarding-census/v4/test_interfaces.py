from hashlib import sha256
from importlib import import_module

flow = import_module("experiments.71-forwarding-census.v4.flows")


def sources(*texts):
    return [flow.abi.Source(sha256(t.encode()).hexdigest(), t) for t in texts]


def from_entry(graph, name="submit"):
    return [r for node, f in graph.nodes.items() if f["fn"]["name"] == name
            for r in graph.cross_paths(node)]


API = """
interface IBus { function send(address to, uint256 n, bytes calldata body) external payable; }
contract Client {
    IBus transport;
    function submit(address dest, uint cost, bytes calldata message) external {
        transport.send{value:cost}(dest, cost, message);
    }
}
"""
BODY = """
contract Mailbox {
    function send(address payable box, uint count, bytes memory x) public payable { deliver(box, x); }
    function deliver(address box, bytes memory x) internal { box.call(x); }
}
"""


def test_structural_signature_different_file_names_and_binding():
    a, b = sources(API, BODY)
    row, = from_entry(flow.Graph([a, b]))
    boundary, helper, call = row["call_path"]
    assert [f["source_sha256"] for f in [boundary, helper, call]] == [a.sha, b.sha, b.sha]
    assert boundary["dispatch"]["binding"] == "conditional_abi_match"
    assert boundary["dispatch"]["argument_expressions"] == ["dest", "cost", "message"]
    assert boundary["dispatch"]["abi_signature"] == "send(address,uint256,bytes)"
    assert row["selector"]["source_parameters"] == [{"index": 2, "name": "message", "path": ""}]
    assert row["target_sources"] == [{"index": 0, "name": "dest", "path": ""}]


def test_implementations_are_independent_and_out_of_scope_files_cannot_supply_a_target():
    a, b, c = sources(API, BODY, BODY.replace("Mailbox", "Archive"))
    assert not from_entry(flow.Graph([a]))
    rows = from_entry(flow.Graph([a, b, c]))
    assert {r["call_path"][0]["dispatch"]["implementation_contract"] for r in rows} == {"Archive", "Mailbox"}
    assert all(r["call_path"][0]["dispatch"]["binding"] == "conditional_abi_match" for r in rows)
    assert not from_entry(flow.Graph(sources(API, BODY.replace("uint count", "bytes32 count"))))
    assert not from_entry(flow.Graph(sources(API.replace("external payable;", "external payable returns (bool);"), BODY)))
    assert not from_entry(flow.Graph(sources(API.replace("external payable;", "external view;"), BODY)))


def test_named_arguments_overloads_and_fixed_selectors():
    typed = API.replace("external payable; }", "external payable; function send(address to, bytes32 n, bytes calldata body) external; }")
    typed = typed.replace("send{value:cost}(dest, cost, message)", "send({body:message, n:cost, to:dest})")
    other_overload = BODY.replace("uint count", "bytes32 count").replace("Mailbox", "Other")
    row, = from_entry(flow.Graph(sources(typed, BODY, other_overload)))
    assert row["call_path"][0]["dispatch"]["implementation_contract"] == "Mailbox"
    assert [s["name"] for s in row["target_sources"]] == ["dest"]
    assert not from_entry(flow.Graph(sources(API.replace("dest, cost, message", 'dest, cost, abi.encodeWithSignature("log(bytes)", message)'), BODY)))


def test_inherited_interface_and_inherited_receiver_across_sources():
    api = "interface IParent {function send(address to, uint n, bytes calldata x) external;} interface IChild is IParent {}"
    shared = "abstract contract Parent { IChild internal transport; }"
    client = API[API.index("contract Client"):].replace("contract Client", "contract Client is Parent").replace("IBus transport;", "").replace("{value:cost}", "")
    row, = from_entry(flow.Graph(sources(api, shared, client, BODY)))
    assert row["call_path"][0]["dispatch"]["receiver_type"] == "IChild"
    assert row["call_path"][0]["dispatch"]["interface_declaration"] == "IParent"


def test_explicit_construction_and_unknown_cast_are_distinct():
    direct = API.replace("transport.send", "IBus(address(new Mailbox())).send")
    indirect = API.replace("transport.send", "IBus(dest).send")
    second = BODY.replace("Mailbox", "Another")
    row, = from_entry(flow.Graph(sources(direct, BODY, second)))
    assert row["call_path"][0]["dispatch"]["binding"] == "explicit_new"
    assert {r["call_path"][0]["dispatch"]["binding"] for r in from_entry(flow.Graph(sources(indirect, BODY, second)))} == {"conditional_abi_match"}


def test_struct_signatures_use_ordered_abi_members_not_parameter_or_struct_names():
    a, b = sources("interface IFoo { struct A { address t; uint[] n; } function relay(A calldata v, bytes calldata p) external; }",
                   "contract Foo { struct B { address payable x; uint256[] v; } function relay(B memory m, bytes memory data) public { m.x.call(data); } }")
    index = flow.abi.InterfaceIndex([a, b])
    signature = ("relay", ("(address,uint256[])", "bytes"))
    assert index.methods(a.sha, "IFoo")[0][3] == signature
    assert len(index.implementations[signature, ()]) == 1


def test_no_cross_project_or_transitive_version_join():
    runner = import_module("experiments.71-forwarding-census.v4.run")
    groups = runner.bundles([{"sha":"a","cases":["one"],"revisions":[]},
                             {"sha":"b","cases":["one"],"revisions":["r1"]},
                             {"sha":"c","cases":["two"],"revisions":["r1"]}])
    assert ("a", "b") in groups and ("b", "c") in groups and ("a", "b", "c") not in groups


def test_nested_mapping_and_array_receivers_have_a_conditional_element_type():
    for declared, expression in [
        ("mapping(uint => mapping(address => IBus)) transport;", "transport[cost][dest]"),
        ("IBus[] transport;", "transport[cost]"),
    ]:
        api = API.replace("IBus transport;", declared).replace("transport.send", expression + ".send")
        row, = from_entry(flow.Graph(sources(api, BODY)))
        link = row["call_path"][0]["dispatch"]
        assert (link["receiver"], link["receiver_type"], link["binding"]) == (expression, "IBus", "conditional_abi_match")


def test_two_interface_boundaries_keep_their_own_sources_and_arguments():
    middle = """
    interface IFinal { function deliver(bytes calldata message, address dest) external; }
    contract Relay {
        IFinal outbox;
        function send(address to, uint n, bytes calldata x) external payable { outbox.deliver(x,to); }
    }
    """
    final = "contract Sink { function deliver(bytes calldata y, address peer) external { peer.call(y); } }"
    row, = from_entry(flow.Graph(sources(API, middle, final)))
    edges = [f["dispatch"] for f in row["call_path"] if "dispatch" in f]
    assert [e["argument_expressions"] for e in edges] == [["dest", "cost", "message"], ["x", "to"]]
    assert row["target_sources"][0]["name"] == "dest"
    assert row["selector"]["source_parameters"][0]["name"] == "message"
