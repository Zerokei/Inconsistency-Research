from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys


EXPERIMENT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("authorization_facts", EXPERIMENT / "tools" / "facts.py")
facts = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = facts
SPEC.loader.exec_module(facts)


SOURCE = '''
contract Context {
    uint256 public count;
    address private owner;
    event Changed(address who);

    modifier onlyOwner() {
        require(msg.sender == owner);
        _;
    }

    function update(address recipient, uint256 amount) external payable onlyOwner {
        require(amount > 0);
        if (msg.value > 0) {
            count += amount;
        }
        (bool ok,) = recipient.call{value: msg.value}("");
        assert(ok);
        emit Changed(recipient);
        delete owner;
        tx.origin;
        block.chainid;
        new Child{salt: bytes32(amount)}();
        assembly { let ignored := 0 }
    }

    function proxy(bytes calldata data) external returns (bytes memory) {
        return address(this).delegatecall(data);
    }
}
'''


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_lex_ignores_comment_and_string_contents_but_keeps_positions():
    source = 'function f() external { /* require(fake); */ string memory s = "tx.origin"; // delete owner;\n require(x); }'
    tokens = facts.lex(source)
    values = [token.value for token in tokens]
    assert "fake" not in values
    assert any(token.kind == "string" and token.value == '"tx.origin"' for token in tokens)
    assert "delete" not in values
    require_token = next(token for token in tokens if token.value == "require")
    assert source[require_token.start:require_token.end] == "require"


def test_extracts_operations_parameters_guards_context_calls_and_effects():
    result = facts.extract_source_facts(SOURCE, "Context.sol", digest(SOURCE))
    operations = result["operations"]
    update = next(item for item in operations if item["name"] == "update")
    assert update["visibility"] == "external"
    assert update["externally_reachable"] is True
    assert [item["name"] for item in update["parameters"]] == ["recipient", "amount"]
    assert len(update["modifiers"]) == 1

    guard_kinds = {item["kind"] for item in result["guards"]}
    assert {"require", "if", "assert", "modifier_application"} <= guard_kinds

    contexts = {item["expression"] for item in result["identity_contexts"]}
    assert {"msg.sender", "tx.origin", "msg.value", "block.chainid"} <= contexts

    effects = {item["kind"] for item in result["effects"]}
    assert {"state_write", "delete", "creation"} <= effects
    assert "emit" in effects
    assert any(item["kind"] == "state_read" for item in result["state_reads"])
    assert any(item["kind"] == "state_write" and item["target"] == "count" for item in result["effects"])

    callees = {item["callee"] for item in result["calls"]}
    assert {"call", "delegatecall"} <= callees
    assert any(item["type"] == "parameter_occurs_in_call" for item in result["relations"])


def test_scope_roles_are_bound_to_exact_dependency_lines():
    source = '''contract Target {\n function run(bytes calldata data) external { address(this).call(data); }\n}\ncontract Helper {\n function call(bytes calldata data) external { address(this).call(data); }\n}\n'''
    lines = source.splitlines(keepends=True)
    # Mark only Helper as dependency-only.
    first = 4
    last = 6
    scope = {"schema_version": 1, "source_sha256": digest(source),
             "dependency_only_sections": [{"original_path": "vendor/Helper.sol",
                                           "start_line": first, "end_line": last,
                                           "sha256": digest("".join(lines[first - 1:last]))}]}
    result = facts.extract_source_facts(source, "Flat.sol", digest(source), scope)
    target_op = next(item for item in result["operations"] if item["name"] == "run")
    helper_op = next(item for item in result["operations"] if item["name"] == "call")
    assert target_op["scope_role"] == "audit_target_with_dependency_only_sections"
    assert helper_op["scope_role"] == "dependency_only"
    assert helper_op["dependency_origin"] == "vendor/Helper.sol"
    assert result["diagnostics"] == []


def test_scope_hash_mismatch_is_a_diagnostic():
    source = "contract Target {}\n"
    scope = {"dependency_only_sections": [{"original_path": "vendor/X.sol",
                                           "start_line": 1, "end_line": 1,
                                           "sha256": "0" * 64}]}
    result = facts.extract_source_facts(source, "Flat.sol", digest(source), scope)
    assert result["diagnostics"][0]["kind"] == "scope_hash_mismatch"


def test_ids_and_serialized_facts_are_deterministic():
    one = facts.extract_source_facts(SOURCE, "Context.sol", digest(SOURCE))
    two = facts.extract_source_facts(SOURCE, "Context.sol", digest(SOURCE))
    assert json.dumps(one, sort_keys=True) == json.dumps(two, sort_keys=True)
    ids = [item["id"] for section in ("contracts", "state_variables", "operations", "guards",
                                        "effects", "calls", "identity_contexts", "relations")
           for item in one[section]]
    assert len(ids) == len(set(ids))


def test_bundle_reader_checks_hash_and_sample_identity():
    source_hash = digest(SOURCE)
    bundle = ("BEGIN NEUTRAL SMART-CONTRACT SAMPLE\n"
              + json.dumps({"sample_id": "sample-x", "scope": []})
              + "\nEND SAMPLE METADATA\n"
              + f"\nBEGIN SOLIDITY SOURCE Context.sol SHA256 {source_hash}\n"
              + SOURCE + "\nEND SOLIDITY SOURCE\n")
    metadata, sources = facts._parse_bundle(bundle, "sample-x", digest(bundle))
    assert metadata["sample_id"] == "sample-x"
    assert sources[0]["source"] == SOURCE
    try:
        facts._parse_bundle(bundle, "sample-y", digest(bundle))
    except facts.FactExtractionError as exc:
        assert "identity mismatch" in str(exc)
    else:
        raise AssertionError("sample identity mismatch was accepted")


def test_reads_existing_neutral_index_without_ground_truth_fields():
    index_path = Path(__file__).resolve().parents[2] / "12-relational-authorization" / "inputs" / "index.json"
    result = facts.facts_for_sample("sample-01", index_path=index_path)
    assert result["source_count"] == len(result["sources"])
    assert result["sources"]
    assert result["operations"]
    assert result["parser_facts"]
    assert all("operation_id" in item and "source_id" in item for item in result["operations"])
    assert all("effect_id" in item and "operation_id" in item and "source_id" in item for item in result["effects"])
    assert all("fact_id" in item and "source_id" in item for item in result["parser_facts"])
    operation_ids = {item["operation_id"] for item in result["operations"]}
    assert all(item["operation_id"] in operation_ids for item in result["effects"])
    assert all(item["source_id"] for section in ("operations", "effects", "parser_facts")
               for item in result[section])
    assert all("source_id" in item["source_ref"] for section in ("operations", "effects", "parser_facts")
               for item in result[section] if "source_ref" in item)
    assert all("gt_id" not in item and "finding_id" not in item for item in result["sources"])
    assert all("diagnostics" in item for item in result["source_details"])
    assert all(item["kind"] != "state_read" for item in result["effects"])
    assert all(item["kind"] != "emit" for item in result["effects"])
    assert any(item["kind"] == "call" for item in result["effects"])
    assert any(item["fact_type"] == "effect" and item.get("kind") == "emit"
               for item in result["parser_facts"])


def test_dependency_operations_are_context_only_and_effect_foreign_keys_resolve():
    index_path = Path(__file__).resolve().parents[2] / "12-relational-authorization" / "inputs" / "index.json"
    result = facts.facts_for_sample("sample-04", index_path=index_path)
    operation_ids = {item["operation_id"] for item in result["operations"]}
    assert operation_ids
    assert all(item["scope_role"] != "dependency_only" for item in result["operations"])
    assert all(item["operation_id"] in operation_ids for item in result["effects"])
    assert any(item["fact_type"] == "operation_context" and item.get("scope_role") == "dependency_only"
               for item in result["parser_facts"])
