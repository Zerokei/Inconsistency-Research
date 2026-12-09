// SPDX-License-Identifier: MIT
pragma solidity 0.8.25;

// Verification model. The boolean receipt records the selected source occurrence.
contract Leaf {
    function C(bool takeBranch, bool allowReturn) external pure returns (bool visited) {
        if (!takeBranch) return false;
        visited = true;
        require(allowReturn);
    }
}

contract Entry {
    Leaf private leaf;

    constructor() {
        leaf = new Leaf();
    }

    modifier reviewAfter(bool allowExit) {
        _;
        require(allowExit);
    }

    function A(bool selectedSite, bool takeBranch, bool cOK, bool bOK, bool aOK)
        external view reviewAfter(aOK) returns (bool)
    {
        return B(selectedSite, takeBranch, cOK, bOK);
    }

    function B(bool selectedSite, bool takeBranch, bool cOK, bool bOK) private view returns (bool) {
        if (!selectedSite) {
            leaf.C(true, true); // Same callee at a different source occurrence.
            return false;
        }
        try leaf.C(takeBranch, cOK) returns (bool visited) {
            require(bOK);
            return visited;
        } catch {
            return false; // The selected child did not return successfully.
        }
    }
}

// Each assertion observes a property of the same invocation, after A returns.
// Both external receivers are constructed in this example and have no setters.
contract ObserveNormalExit {
    Entry private entry;

    constructor() {
        entry = new Entry();
    }

    function completePath() external view {
        bool matched = entry.A(true, true, true, true, true);
        assert(!matched);
    }

    function aRevertsAfterItsReturnStatement() external view {
        bool matched = entry.A(true, true, true, true, false);
        assert(!matched);
    }

    function bRevertsAfterC() external view {
        bool matched = entry.A(true, true, true, false, true);
        assert(!matched);
    }

    function caughtCDoesNotCompleteThePath() external view {
        bool matched = entry.A(true, true, false, true, true);
        assert(!matched);
    }

    function aCanReturnDespiteCaughtC() external view {
        entry.A(true, true, false, true, true);
        assert(false); // Independent control: can the observer resume at all?
    }

    function anotherCallsite() external view {
        bool matched = entry.A(false, true, true, true, true);
        assert(!matched);
    }

    function anotherBranchInsideC() external view {
        bool matched = entry.A(true, false, true, true, true);
        assert(!matched);
    }
}
