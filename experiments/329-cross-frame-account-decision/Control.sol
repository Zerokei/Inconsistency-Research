// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract Display {
    bool private shown;
    function left(bool flag) internal pure returns (bool answer) {
        if (flag) answer = true;
    }
    function right(bool flag) internal pure returns (bool answer) {
        if (flag) answer = true;
    }

    function independent(bool a, bool b) external {
        if (!left(a) && right(b)) shown = true;
    }
    function same(bool a) external {
        if (!left(a) && right(a)) shown = true;
    }
    function repeat(bool a, bool b) external {
        if (left(a) && !left(b)) shown = true;
    }
    function disjunction(bool a, bool b) external {
        if (!(left(a) || right(b))) shown = true;
    }
}
