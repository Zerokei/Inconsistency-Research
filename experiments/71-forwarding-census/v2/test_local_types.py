from importlib import import_module

import pytest

reader = import_module("experiments.71-forwarding-census.v2.flows")
old_tests = import_module("experiments.71-forwarding-census.test_flows")


@pytest.mark.parametrize("test_name", sorted(name for name in vars(old_tests) if name.startswith("test_")))
def test_original_source_shapes_with_v2(monkeypatch, test_name):
    monkeypatch.setattr(old_tests, "analyze_source", reader.analyze_source)
    getattr(old_tests, test_name)()


@pytest.mark.parametrize("assignment", ["= items[0];", "; item = items[0];"])
@pytest.mark.parametrize("location", ["memory", "calldata"])
def test_struct_declarations_retain_receiver_and_input_source(assignment, location):
    source = f"""
        contract Dispatcher {{
            struct storageParcel {{ address endpoint; bytes message; }}
            function deliver(storageParcel[] calldata items) external {{
                storageParcel {location} item {assignment}
                item.endpoint.call(item.message);
            }}
        }}
    """
    row, = reader.analyze_source(source)
    assert row["call"]["target_expr"] == "item.endpoint"
    assert row["selector"]["source_parameters"] == [{"index": 0, "name": "items", "path": "[*].message"}]
    assert row["target_sources"] == [{"index": 0, "name": "items", "path": "[*].endpoint"}]


def test_address_shadow_only_applies_inside_its_block():
    source = """
        interface Peer { function call(bytes calldata message) external; }
        contract Dispatcher {
            Peer endpoint;
            function deliver(address receiver, bytes calldata message) external {
                endpoint.call(message);
                {
                    address payable endpoint;
                    endpoint = payable(receiver);
                    endpoint.call(message); // local address
                }
                endpoint.call(message);
            }
        }
    """
    row, = reader.analyze_source(source)
    assert "local address" in source.splitlines()[row["call"]["line"] - 1]


def test_interface_call_and_fixed_selector_stay_out_after_split_declaration():
    source = """
        interface Peer { function call(bytes calldata data) external; }
        contract Dispatcher {
            struct Addressed { address destination; }
            struct Typed { Peer destination; }
            function typed(Typed calldata argument, bytes calldata input) external {
                Typed calldata record;
                record = argument;
                record.destination.call(input);
            }
            function fixedFunction(Addressed calldata argument, bytes calldata input) external {
                Addressed calldata record;
                record = argument;
                record.destination.call(abi.encodeWithSelector(0x12345678, input));
            }
        }
    """
    assert reader.analyze_source(source) == []


def test_assignment_return_and_assembly_do_not_declare_solidity_locals():
    source = """
        Library.Record[4][] storage records;
        amount = other;
        obj.member = other;
        delete temp;
        assembly ("memory-safe") { let local := 0 }
        return amount;
    """
    types = reader.FunctionTypes({}, reader.v1._tokenize(source))
    assert types.at(source.index("return")) == {"records": "Library . Record [ 4 ] [ ]"}
    assert [binding.name for binding in types.locals] == ["records"]


def test_loop_declaration_scope_ends_at_its_body():
    source = """
        for (address dst = first; flag; flag = false) { use(dst); }
        use(after);
    """
    types = reader.FunctionTypes({"dst": "Peer"}, reader.v1._tokenize(source))
    assert types.at(source.index("use(dst)"))["dst"] == "address"
    assert types.at(source.index("use(after)"))["dst"] == "Peer"


def test_declared_array_type_matches_using_for_receiver_type():
    source = """
        library Courier {
            function send(bytes32[] memory self, address box, bytes calldata content) internal {
                box.call(content);
            }
        }
        contract Dispatcher {
            using Courier for bytes32[];
            function deliver(bytes32[] calldata items, address box, bytes calldata content) external {
                bytes32[] calldata batch;
                batch = items;
                batch.send(box, content);
            }
        }
    """
    row, = reader.analyze_source(source)
    assert row["call"]["declaration"] == "Courier"
    assert row["selector"]["source_parameters"] == [{"index": 2, "name": "content", "path": ""}]
