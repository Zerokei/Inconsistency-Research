// SPDX-License-Identifier: MIT
pragma solidity 0.8.25;

interface IChild { function inner(bool result) external returns (bool); }

contract Gate {
    mapping(address => uint256) internal participants;
    modifier registered() { require(participants[msg.sender] == 1); _; }
}

contract Example is Gate {
    modifier begin(bool allowed) { require(allowed); _; }
    modifier end(bool allowed) { _; require(allowed); }
    modifier twice() { _; _; }
    modifier sometimes(bool active) { if (active) { _; } }
    modifier checked(bool allowed) { check(allowed); _; }

    function root(bool b, bool a) external end(a) returns (bool) {
        return /*middle*/middle(b);
    }
    function noRootExit() external end(false) returns (bool) {
        return /*rootFail*/middle(true);
    }
    function noMiddleExit() external returns (bool) { return /*midFail*/middle(false); }
    function middle(bool allowed) private returns (bool) {
        bool answer = /*inner*/inner(true);
        require(allowed);
        return answer;
    }
    function inner(bool result) public returns (bool) {
        (bool ok,) = address(this)./*leaf*/call("");
        check(ok);
        return result;
    }
    function check(bool ok) private pure {
        if (!ok) { assembly { let size := returndatasize() returndatacopy(0, 0, size) revert(0, size) } }
    }
    function guarded() external registered { address(this)./*registered*/call(""); }
    function refused() external begin(false) { address(this)./*refused*/call(""); }
    function repeated() external twice { address(this)./*twice*/call(""); }
    function skipped() external sometimes(false) { address(this)./*skipped*/call(""); }
    function helperGate() external checked(false) { address(this)./*helperGate*/call(""); }
    function sibling(bool pick) external {
        if (pick) { address(this)./*rejectedSite*/call(""); revert(); }
        address(this)./*acceptedSite*/call("");
    }
    function early(bool choose) external {
        address(this)./*early*/call("");
        if (choose) return;
        revert();
    }
    function falseReturnOk() external returns (bool) { return /*falseOk*/inner(false); }
    function falseReturnRejected() external { require(/*falseRejected*/inner(false)); }
    function ignoreFailure() external {
        (bool ok,) = address(this)./*mustFail*/call("");
        require(!ok);
    }
    function rawExit() external {
        address(this)./*rawExit*/call("");
        assembly { stop() }
        revert();
    }
    function externalChild(IChild child, bool keep) external returns (bool) {
        try child./*trySite*/inner(keep) returns (bool answer) {
            require(answer);
            return false;
        } catch { return true; }
    }
    function caughtOnly(IChild child) external returns (bool) {
        return this./*caughtOnly*/externalChild(child, false);
    }
    function abortLeaf() external { address(this)./*abortingLeaf*/call(""); revert(); }
    function catchChild() external returns (bool) {
        try this./*catchChild*/abortLeaf() { return false; } catch { return true; }
    }
    function catchOther() external {
        address(this)./*earlierCall*/call("");
        try this.abortLeaf() { revert(); } catch { return; }
    }
    function identity(address earlier) public {
        address(this)./*senderLeaf*/call("");
        require(msg.sender != earlier);
    }
    function sameSender() external { /*inFrame*/identity(msg.sender); }
    function changedSender() external { this./*nextFrame*/identity(msg.sender); }
    function flip(bool v) external returns (bool) { return v; }
    function unknownReturn(bool v) private returns (bool r) {
        r = false;
        address(this)./*stale*/call("");
        return this.flip(v);
    }
    function takeUnknown(bool v) external { require(/*fresh*/unknownReturn(v)); }
    function loopMayReturn(bool take) external {
        for (uint i; i < 2; ++i) { address(this)./*loopReturn*/call(""); if (take) return; }
        revert();
    }
    function loopThenRevert() external {
        for (uint i; i < 2; ++i) { address(this)./*loopAbort*/call(""); }
        revert();
    }
    function shortData() external returns (bool) {
        address(this)./*short*/call("");
        bytes memory data = hex"00";
        return abi.decode(data, (bool));
    }
    function acceptFlag(bool flag) external pure { require(flag); }
    function twiceAtSite(bool again) private returns (bool) {
        (bool ok,) = address(this)./*firstVisit*/call(abi.encodeCall(this.acceptFlag, (again)));
        if (again) {
            bool second = twiceAtSite(false);
            require(!second);
        }
        return ok;
    }
    function outerVisit() external { require(/*outerVisit*/twiceAtSite(true)); }
    receive() external payable {}
}
