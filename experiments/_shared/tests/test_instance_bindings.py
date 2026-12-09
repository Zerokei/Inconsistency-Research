import hashlib
import json

import pytest

from src.detection import instance_bindings
from src.detection.instance_bindings import InstanceBindingError, load_instance_bindings


@pytest.fixture
def binding_case_files(tmp_path):
    directory = "datasets/test_cases/instance-fixture"
    case_dir = tmp_path / directory
    config_path = case_dir / "description/assets/instance-bindings.json"
    config_path.parent.mkdir(parents=True)
    source_files = []
    sources = {
        "buggy/Holder.sol": (
            'import {Base as LeftBase} from "./left/Base.sol";\n'
            'import {Ancestor as Unrelated} from "./right/Base.sol";\n'
            "contract Holder is LeftBase {}\n"
        ),
        "buggy/left/Base.sol": (
            "interface IPeer {}\n"
            "contract Ancestor { address internal peer; IPeer internal typedPeer; uint256 internal amount; }\n"
            "contract Base is Ancestor {}\n"
        ),
        "buggy/right/Base.sol": "contract Ancestor { address internal peer; }\n",
        "buggy/left/Peer.sol": "contract Peer {}\n",
        "buggy/right/Peer.sol": "contract Peer {}\n",
    }
    for source_unit, content in sources.items():
        path = case_dir / source_unit
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = ("pragma solidity ^0.8.0;\n" + content).encode()
        path.write_bytes(raw)
        source_files.append({
            "path": f"{directory}/{source_unit}",
            "sha256": hashlib.sha256(raw).hexdigest(),
        })

    inherited_field = {
        "source_unit": "buggy/left/Base.sol",
        "declaring_contract": "Ancestor",
        "name": "peer",
    }
    config = {
        "schema_version": 1,
        "instances": {
            "firstHolder": {"source_unit": "buggy/Holder.sol", "contract": "Holder"},
            "secondHolder": {"source_unit": "buggy/Holder.sol", "contract": "Holder"},
            "leftPeer": {"source_unit": "buggy/left/Peer.sol", "contract": "Peer"},
            "rightPeer": {"source_unit": "buggy/right/Peer.sol", "contract": "Peer"},
        },
        "bindings": [
            {"from_instance": "firstHolder", "field": inherited_field.copy(), "to_instance": "leftPeer"},
            {"from_instance": "secondHolder", "field": inherited_field.copy(), "to_instance": "rightPeer"},
        ],
    }
    case = {"case_id": "instance-fixture", "directory": directory, "source_files": source_files}
    return case, config_path, config


def contract_node(contract_id, name, *ancestors, kind="contract", declarations=()):
    return {
        "id": contract_id,
        "nodeType": "ContractDefinition",
        "contractKind": kind,
        "abstract": False,
        "name": name,
        "linearizedBaseContracts": [contract_id, *ancestors],
        "nodes": list(declarations),
    }


@pytest.fixture
def binding_case(binding_case_files, monkeypatch):
    # Relevant Solidity AST fields, grouped by each entry's source map.
    address = {"nodeType": "ElementaryTypeName", "name": "address"}
    uint256 = {"nodeType": "ElementaryTypeName", "name": "uint256"}
    peer_interface = {"nodeType": "UserDefinedTypeName", "referencedDeclaration": 7}

    def state_field(node_id, scope, name, type_name):
        return {
            "id": node_id,
            "nodeType": "VariableDeclaration",
            "name": name,
            "scope": scope,
            "stateVariable": True,
            "constant": False,
            "mutability": "mutable",
            "typeName": type_name,
        }

    source_nodes = {
        "buggy/Holder.sol": [contract_node(6, "Holder", 14, 11)],
        "buggy/left/Base.sol": [
            contract_node(7, "IPeer", kind="interface"),
            contract_node(11, "Ancestor", declarations=[
                state_field(10, 11, "peer", address),
                state_field(12, 11, "amount", uint256),
                state_field(13, 11, "typedPeer", peer_interface),
            ]),
            contract_node(14, "Base", 11),
        ],
        "buggy/right/Base.sol": [
            contract_node(22, "Ancestor", declarations=[state_field(21, 22, "peer", address)]),
        ],
        "buggy/left/Peer.sol": [contract_node(17, "Peer")],
        "buggy/right/Peer.sol": [contract_node(25, "Peer")],
    }

    def compile_sources(sources, entry_units):
        imports = {"buggy/Holder.sol": ("buggy/left/Base.sol", "buggy/right/Base.sol")}
        asts = {
            unit: {"nodeType": "SourceUnit", "nodes": source_nodes[unit]}
            for unit in sources
        }
        return {
            entry: {unit: asts[unit] for unit in (entry, *imports.get(entry, ()))}
            for entry in entry_units
        }

    monkeypatch.setattr(instance_bindings, "_compile_sources", compile_sources)
    return binding_case_files


def write_config(path, config):
    raw = json.dumps(config).encode()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def test_distinguishes_same_basename_and_instances_of_same_declaration(tmp_path, binding_case):
    case, path, config = binding_case
    write_config(path, config)

    result = load_instance_bindings(case, root=tmp_path)

    assert result == config
    assert result["instances"]["firstHolder"] == result["instances"]["secondHolder"]
    assert {
        row["from_instance"]: result["instances"][row["to_instance"]]["source_unit"]
        for row in result["bindings"]
    } == {
        "firstHolder": "buggy/left/Peer.sol",
        "secondHolder": "buggy/right/Peer.sol",
    }


def test_deployment_signer_is_an_address_target_only(tmp_path, binding_case):
    case, path, config = binding_case
    config["instances"]["deployer"] = {"role": "deployment_signer"}
    edge = config["bindings"][0]
    edge["to_instance"] = "deployer"
    write_config(path, config)
    assert load_instance_bindings(case, root=tmp_path) == config
    edge["field"]["name"] = "typedPeer"
    write_config(path, config)
    with pytest.raises(InstanceBindingError, match="requires an address field"):
        load_instance_bindings(case, root=tmp_path)
    edge["from_instance"] = "deployer"
    write_config(path, config)
    with pytest.raises(InstanceBindingError, match="contract as its source"):
        load_instance_bindings(case, root=tmp_path)


@pytest.mark.parametrize("declaring_unit, declaring_contract, error", [
    ("buggy/right/Base.sol", "Ancestor", "does not declare a field"),
    ("buggy/left/Base.sol", "Base", "no unique state variable"),
    ("buggy/Holder.sol", "Holder", "no unique state variable"),
])
def test_requires_the_inherited_fields_exact_declaration(
    tmp_path, binding_case, declaring_unit, declaring_contract, error,
):
    case, path, config = binding_case
    field = config["bindings"][0]["field"]
    field.update(source_unit=declaring_unit, declaring_contract=declaring_contract)
    write_config(path, config)

    with pytest.raises(InstanceBindingError, match=error):
        load_instance_bindings(case, root=tmp_path)


@pytest.mark.parametrize("to_instance, error", [
    ("leftPeer", "duplicate binding"),
    ("rightPeer", "conflicting binding"),
])
def test_rejects_repeated_binding_for_one_instance_field(tmp_path, binding_case, to_instance, error):
    case, path, config = binding_case
    config["bindings"].append({**config["bindings"][0], "to_instance": to_instance})
    write_config(path, config)

    with pytest.raises(InstanceBindingError, match=error):
        load_instance_bindings(case, root=tmp_path)


@pytest.mark.parametrize("source_unit", [
    "Peer.sol",
    "buggy/Peer.sol",
    "buggy/left/../right/Peer.sol",
    "/buggy/left/Peer.sol",
])
def test_rejects_noncanonical_or_unregistered_source_units(tmp_path, binding_case, source_unit):
    case, path, config = binding_case
    config["instances"]["leftPeer"]["source_unit"] = source_unit
    write_config(path, config)

    with pytest.raises(InstanceBindingError):
        load_instance_bindings(case, root=tmp_path)


def test_rejects_unknown_instance(tmp_path, binding_case):
    case, path, config = binding_case
    config["bindings"][0]["to_instance"] = "undeclaredPeer"
    write_config(path, config)

    with pytest.raises(InstanceBindingError, match="unknown instance"):
        load_instance_bindings(case, root=tmp_path)


def test_rejects_contract_missing_from_declared_source_unit(tmp_path, binding_case):
    case, path, config = binding_case
    config["instances"]["leftPeer"]["source_unit"] = "buggy/left/Base.sol"
    write_config(path, config)

    with pytest.raises(InstanceBindingError, match="no unique Solidity contract declaration"):
        load_instance_bindings(case, root=tmp_path)


def test_rejects_integer_state_field(tmp_path, binding_case):
    case, path, config = binding_case
    config["bindings"][0]["field"]["name"] = "amount"
    write_config(path, config)

    with pytest.raises(InstanceBindingError, match="requires a scalar address or contract reference"):
        load_instance_bindings(case, root=tmp_path)


def test_accepts_interface_typed_field(tmp_path, binding_case):
    case, path, config = binding_case
    row = config["bindings"][0]
    config["bindings"].append({**row, "field": {**row["field"], "name": "typedPeer"}})
    write_config(path, config)

    assert load_instance_bindings(case, root=tmp_path) == config


def test_rejects_malformed_config(tmp_path, binding_case):
    case, path, _ = binding_case
    path.write_text("{", encoding="utf-8")

    with pytest.raises(InstanceBindingError, match="invalid instance bindings JSON"):
        load_instance_bindings(case, root=tmp_path)


def test_rejects_duplicate_instance_keys_before_json_can_overwrite_them(tmp_path, binding_case):
    case, path, config = binding_case
    raw = json.dumps(config).replace('"firstHolder": {', '"firstHolder": {}, "firstHolder": {', 1)
    path.write_text(raw, encoding="utf-8")

    with pytest.raises(InstanceBindingError, match="duplicate JSON member"):
        load_instance_bindings(case, root=tmp_path)


def test_without_config_returns_empty_bindings(tmp_path, binding_case_files, monkeypatch):
    case, _, _ = binding_case_files

    def fail_if_compiled(*args):
        pytest.fail("a case without instance bindings should not require a Solidity compiler")

    monkeypatch.setattr(instance_bindings, "_compile_sources", fail_if_compiled)

    assert load_instance_bindings(case, root=tmp_path) == {
        "schema_version": 1,
        "instances": {},
        "bindings": [],
    }


def test_registered_config_cannot_disappear(tmp_path, binding_case):
    case, path, config = binding_case
    expected_sha256 = write_config(path, config)
    path.unlink()

    with pytest.raises(InstanceBindingError, match="cannot read"):
        load_instance_bindings(case, root=tmp_path, expected_sha256=expected_sha256)


def test_saved_config_hash_covers_exact_bytes(tmp_path, binding_case):
    case, path, config = binding_case
    expected_sha256 = write_config(path, config)

    assert load_instance_bindings(case, root=tmp_path, expected_sha256=expected_sha256) == config
    path.write_bytes(path.read_bytes() + b"\n")

    with pytest.raises(InstanceBindingError, match="SHA-256 mismatch"):
        load_instance_bindings(case, root=tmp_path, expected_sha256=expected_sha256)


def test_rejects_changes_to_registered_source_bytes(tmp_path, binding_case):
    case, path, config = binding_case
    write_config(path, config)
    source = tmp_path / case["directory"] / "buggy/left/Base.sol"
    source.write_bytes(source.read_bytes() + b"\n")

    with pytest.raises(InstanceBindingError, match="SHA-256 mismatch"):
        load_instance_bindings(case, root=tmp_path)


def test_compiler_only_imports_respect_registry_and_target_scope(tmp_path, binding_case_files):
    case, path, config = binding_case_files
    write_config(path, config)
    # Use the real compiler: this file imports a dependency outside source_files.
    case_dir = tmp_path / case["directory"]
    source = case_dir / "buggy/left/Peer.sol"
    source.write_text('pragma solidity ^0.8.0; import "pkg/Needed.sol"; contract Peer is Needed {}')
    record = next(s for s in case["source_files"] if s["path"].endswith("left/Peer.sol"))
    record["sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    imports = case_dir / instance_bindings.IMPORTS_PATH
    bundle = {"language": "Solidity", "sources": {"pkg/Needed.sol": {"content": "contract Needed {}"}}}
    digest = write_config(imports, bundle)
    with pytest.raises(InstanceBindingError, match="cannot resolve"):
        load_instance_bindings(case, root=tmp_path)
    case["assets"] = [{"path": imports.relative_to(tmp_path).as_posix(), "sha256": digest}]
    assert load_instance_bindings(case, root=tmp_path) == config
    config["instances"]["leftPeer"] = {"source_unit": "pkg/Needed.sol", "contract": "Needed"}
    write_config(path, config)
    with pytest.raises(InstanceBindingError, match="unregistered Solidity source"):
        load_instance_bindings(case, root=tmp_path)
    config["instances"]["leftPeer"] = {"source_unit": "buggy/left/Peer.sol", "contract": "Peer"}
    write_config(path, config)
    bundle["sources"]["buggy/Holder.sol"] = {"content": "contract Holder {}"}
    new_digest = write_config(imports, bundle)
    with pytest.raises(InstanceBindingError, match="SHA-256 mismatch"):
        load_instance_bindings(case, root=tmp_path)
    case["assets"][0]["sha256"] = new_digest
    with pytest.raises(InstanceBindingError, match="shadowed"):
        load_instance_bindings(case, root=tmp_path)
