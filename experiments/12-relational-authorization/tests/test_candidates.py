from __future__ import annotations

import importlib.util
import json
from pathlib import Path


EXPERIMENT = Path(__file__).resolve().parents[1]
TOOLS = EXPERIMENT / "tools"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


candidates = load_module("ac12_candidates", TOOLS / "candidates.py")


def rules(source: str) -> set[str]:
    functions = list(candidates._iter_functions(source))
    found = []
    for function in functions:
        found.extend(candidates._rules_for_function(
            function, source, sample_id="sample-test", file="Test.sol",
            source_hash="0" * 64, spans=[]
        ))
    found.extend(candidates._sibling_gate_candidates(
        source, functions, sample_id="sample-test", file="Test.sol",
        source_hash="0" * 64, spans=[]
    ))
    return {item["rule"] for item in found}


def test_default_zero_identity_comparison_candidate():
    source = """
    contract Registry {
      mapping(address => address) proxy;
      function configure(address owner) external {
        address vaultOwner = lookup(owner);
        address current = proxy[msg.sender];
        if (current != vaultOwner && vaultOwner != msg.sender) revert();
        state = true;
      }
    }
    """
    assert "default_zero_identity_comparison" in rules(source)


def test_sibling_gate_difference_candidate():
    source = """
    contract Account {
      function transferOut(address to) external onlyOwner { token.transfer(to, 1); }
      function emergencyTransfer(address to) external { token.transfer(to, 1); }
    }
    """
    assert "sibling_gate_coverage_difference" in rules(source)


def test_domain_key_omission_candidate():
    source = """
    contract Port {
      mapping(address => address) accounts;
      function accountFor(address user, uint256 srcChainId) external view returns (address) {
        return accounts[user];
      }
    }
    """
    assert "identity_domain_key_omission" in rules(source)


def test_erc721_operator_subject_candidate():
    source = """
    contract Fund {
      function redeem(uint256 tokenId) external {
        require(nft.isApprovedOrOwner(msg.sender, tokenId));
        require(nft.isApprovedForAll(msg.sender, address(this)));
      }
    }
    """
    assert "erc721_owner_operator_subject_mismatch" in rules(source)


def test_allowed_caller_owner_guard_candidate():
    source = """
    contract Generator {
      address allowedCaller;
      function initialize() external onlyOwner { state = true; }
      function setAllowedCaller(address a) external onlyOwner { allowedCaller = a; }
    }
    contract Caller {
      function trigger(Generator generator) external { generator.initialize(); }
    }
    """
    assert "allowed_caller_owner_guard_mismatch" in rules(source)


def test_deterministic_public_creation_candidate():
    source = """
    contract Factory {
      function create(address asset) external returns(address) {
        return address(new Join{salt: keccak256(abi.encode(asset))}());
      }
    }
    """
    assert "public_deterministic_creation_substep" in rules(source)


def test_arbitrary_calldata_and_payer_candidates():
    source = """
    contract Router {
      function route(bytes calldata data) external { pool.call(data); }
      function deposit(uint256 amount, address payer, address router) external {
        token.transferFrom(router, address(this), amount);
      }
    }
    """
    found = rules(source)
    assert "arbitrary_calldata_cross_identity_call" in found
    assert "caller_selected_transfer_from_payer" in found


def test_current_frozen_inputs_return_candidates_without_answer_metadata():
    index = json.loads((EXPERIMENT / "inputs" / "index.json").read_text())
    for group in index["groups"]:
        result = candidates.candidates_for_sample(group["sample_id"])
        assert result["input_bundle_sha256"] == group["bundle_sha256"]
        assert result["candidate_count"] == len(result["candidates"])
        for item in result["candidates"]:
            assert item["status"] == "structural_candidate_requires_review"
            assert "gt_id" not in item
            assert "finding_id" not in item
            assert item["source_refs"]


def test_dependency_only_sections_cannot_emit_findings():
    source = """
    contract Context {
      function mockPath(bytes calldata payload) external {
        address(this).call(payload);
      }
    }
    """
    fn = list(candidates._iter_functions(source))[0]
    span = [(fn["start_line"], fn["end_line"])]
    found = candidates._rules_for_function(
        fn, source, sample_id="sample-test", file="JoinFactory.sol",
        source_hash="0" * 64, spans=span
    )
    assert found == []

