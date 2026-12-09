from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

from build_dependency_contexts import imports


def test_import_parser_covers_all_solidity_import_forms_and_ignores_non_code():
    source = r'''
        // import "./Comment.sol";
        /* import {Fake} from "./BlockComment.sol"; */
        string constant EXAMPLE = "import './String.sol';";
        import "./Helpers.sol" as Helpers;
        import {A, B as C} from "./Named.sol";
        import * as Wild from "./Wildcard.sol";
        import "./Plain.sol";
    '''
    assert imports(source) == [
        "./Helpers.sol", "./Named.sol", "./Wildcard.sol", "./Plain.sol"
    ]


def test_import_parser_ignores_keyword_inside_other_identifier():
    assert imports('uint importing; string x = "import \\\"./No.sol\\\";";') == []
