from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

from audit_dependency_descriptors_v2 import resolve_import
from build_dependency_contexts import imports


def test_import_parser_ignores_comment_text():
    source = '''
    // import "missing/line-comment.sol";
    /* import "missing/block-comment.sol"; */
    import "./real.sol";
    string constant NOTE = "// import \\\"not-an-import.sol\\\";";
    '''
    assert imports(source) == ["./real.sol"]


def test_recorded_remappings_resolve_from_context_source_dir():
    available = {
        "__deps__/openzeppelin/token/ERC20/IERC20.sol",
        "src/contracts/token/Token.sol",
        "lib/openzeppelin-contracts/contracts/token/ERC20/IERC20.sol",
    }
    c4b_base = resolve_import(
        "src/contracts/token/Token.sol",
        "@openzeppelin/contracts/token/ERC20/IERC20.sol",
        available,
        [("@openzeppelin/contracts/", "__deps__/openzeppelin/")],
    )
    assert c4b_base == "__deps__/openzeppelin/token/ERC20/IERC20.sol"


def test_c4a_remapping_target_is_normalized_relative_to_source_dir():
    available = {"__deps__/openzeppelin/contracts/token/ERC20/IERC20.sol"}
    resolved = resolve_import(
        "src/Token.sol",
        "@openzeppelin/contracts/token/ERC20/IERC20.sol",
        available,
        [("@openzeppelin/contracts/", "src/__deps__/openzeppelin/contracts/")],
        mode="c4a",
    )
    assert resolved == "__deps__/openzeppelin/contracts/token/ERC20/IERC20.sol"
