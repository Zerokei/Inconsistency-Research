"""Explicit test directories can be pruned without widening old policies."""
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import source_scope_pruning_v3 as old
import source_scope_pruning_v4 as scope


@pytest.mark.parametrize("directory", ["mock", "mocks", "test", "tests"])
def test_only_selected_sections_are_removed(directory):
    name = f"contracts/{directory}/Fixture.sol"
    raw = (f"// File {name}\ncontract Fixture {{}}\n"
           "// File contracts/TestNamedProduction.sol\ncontract Production {}\n").encode()
    filtered, mapping, excluded = scope.prune(raw, [name])
    assert filtered == b"// File contracts/TestNamedProduction.sol\ncontract Production {}\n"
    assert mapping == {3: 1, 4: 2}
    assert excluded[0]["contracts"] == ["Fixture"]


@pytest.mark.parametrize("name", ["contracts/testimony/A.sol", "contracts/test/../A.sol", "contracts/Test.sol"])
def test_other_paths_are_not_eligible(name):
    with pytest.raises(ValueError, match="eligible"):
        scope.prune(f"// File {name}\ncontract A {{}}\n".encode(), [name])


def test_previous_version_still_rejects_test_directory():
    raw = b"// File contracts/test/A.sol\ncontract A {}\n"
    with pytest.raises(ValueError, match="eligible"):
        old.prune(raw, ["contracts/test/A.sol"])
    assert scope.POLICY != old.POLICY
