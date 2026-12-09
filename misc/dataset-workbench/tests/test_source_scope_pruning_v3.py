"""Both upstream mock directory spellings require explicit section selection."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import source_scope_pruning_v2 as legacy
import source_scope_pruning_v3 as scope


@pytest.mark.parametrize("directory", ["mock", "mocks"])
def test_whole_mock_section_removal_preserves_other_bytes(directory):
    name = f"contracts/{directory}/Fixture.sol"
    prefix = b"pragma solidity ^0.8.13;\n"
    section = f"// File {name}\ncontract Fixture {{}}\n".encode()
    retained = b"// File contracts/MockNamedProduction.sol\ncontract Production {}\n"
    new, mapping, removed = scope.prune(prefix + section + retained, [name])
    assert new == prefix + retained
    assert mapping == {1: 1, 4: 2, 5: 3}
    assert removed[0]["contracts"] == ["Fixture"]
    assert removed[0]["original_path"] == name


@pytest.mark.parametrize("name", [
    "contracts/Mock.sol", "contracts/mockery/A.sol", "contracts/mock/../A.sol",
    "contracts/mocks/A.txt", "test/A.sol",
])
def test_unapproved_paths_are_rejected(name):
    with pytest.raises(ValueError, match="eligible"):
        scope.prune(f"// File {name}\ncontract A {{}}\n".encode(), [name])


def test_legacy_policy_is_unchanged():
    raw = b"// File contracts/mock/A.sol\ncontract A {}\n"
    with pytest.raises(ValueError, match="eligible"):
        legacy.prune(raw, ["contracts/mock/A.sol"])
    assert scope.POLICY != legacy.POLICY


def test_removed_evidence_cannot_be_rebound():
    raw = b"// File contracts/mock/A.sol\ncontract A {}\n// File contracts/B.sol\ncontract B {}\n"
    _, mapping, _ = scope.prune(raw, ["contracts/mock/A.sol"])
    with pytest.raises(ValueError, match="intersects"):
        scope.remap_span(2, 4, mapping)
