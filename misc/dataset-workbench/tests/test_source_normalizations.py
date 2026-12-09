from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import source_normalizations as normalization


def test_exact_transform_is_count_bound_and_line_preserving():
    raw = b"pragma solidity 0.4.10;\nassembly {\n  call()\n}\n"
    changes = [{
        "id": "pragma",
        "old": "pragma solidity 0.4.10;",
        "new": "pragma solidity 0.4.17;",
        "expected_count": 1,
        "semantic_reason": "compiler compatibility",
    }]
    updated = normalization.transform(raw, changes)
    assert updated == raw.replace(b"0.4.10", b"0.4.17")
    assert len(updated.splitlines()) == len(raw.splitlines())


def test_exact_transform_rejects_unexpected_match_count():
    change = [{
        "id": "pragma",
        "old": "old",
        "new": "new",
        "expected_count": 2,
        "semantic_reason": "fixture",
    }]
    with pytest.raises(ValueError, match="expected 2 exact matches, found 1"):
        normalization.transform(b"old", change)


def test_semantic_abi_ignores_only_compiler_added_mutability_field():
    old = [{"constant": True, "name": "owner", "outputs": [], "type": "function"}]
    new = [{
        "constant": True,
        "name": "owner",
        "outputs": [],
        "stateMutability": "view",
        "type": "function",
    }]
    assert normalization.normalize_abi(old) == normalization.normalize_abi(new)
    changed = [{**new[0], "name": "admin"}]
    assert normalization.normalize_abi(old) != normalization.normalize_abi(changed)
