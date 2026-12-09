// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract Ledger {
    address internal immutable owner = msg.sender;
    address internal immutable destination = address(this);
    mapping(address => uint256) private booked;
    uint256 public batches;

    function balanceOf(address a) external view returns (uint256) { return booked[a]; }

    function anyMember(address[] memory group) internal pure returns (bool) {
        for (uint256 i; i < group.length; i++) {
            if (group[i] != address(0)) return true;
        }
        return false;
    }

    function noneInvalid(address[] memory group) internal pure returns (bool) {
        uint256 cursor;
        while (group.length > cursor) {
            if (group[cursor] == address(0)) return false;
            cursor++;
        }
        return true;
    }

    function requireMember(address[] memory group, address recipient) external {
        require(anyMember(group));
        require(msg.sender == owner);
        booked[recipient] += 1;
    }

    function optionalMembers(address[] memory group, address recipient) external {
        require(noneInvalid(group));
        require(msg.sender == owner);
        booked[recipient] += 1;
    }

    function equivalentGuard(address[] memory group, address recipient) external {
        require(noneInvalid(group));
        address who = msg.sender;
        if (owner != who) revert();
        booked[recipient] += 1;
    }

    function unrelatedGate(address[] memory group, address recipient, address reporter) external {
        require(noneInvalid(group));
        require(recipient == destination);
        require(reporter == msg.sender);
        require(msg.sender == owner);
        booked[recipient] += 1;
    }

    function counted(address[] memory group, address recipient) external {
        uint256 count = group.length;
        require(count != 0);
        require(noneInvalid(group));
        require(msg.sender == owner);
        booked[recipient] += 1;
    }

    function copies(address[] memory group, address recipient) external {
        address[] memory aliasOfGroup = group;
        address[] memory others = new address[](aliasOfGroup.length);
        require(anyMember(others));
        booked[recipient] += 1;
    }

    function sameSize(address[] memory a, address[] memory b) external {
        require(a.length == b.length);
        require(noneInvalid(a));
        batches++;
    }

    function skippedEffect(address[] memory group) external {
        for (uint256 i; i < group.length; i++) booked[group[i]] += 1;
    }

    function afterCheck(address[] memory group, address recipient) external {
        booked[recipient] += 1;
        require(anyMember(group));
    }

    function inspectFirst(address[] memory group) external {
        require(group[0] == msg.sender);
        batches++;
    }

    function postTest(address[] memory group) external {
        uint256 i;
        do { i++; } while (i < group.length);
        batches++;
    }

    function storageBound(address[] memory group, address recipient) external {
        require(msg.sender == owner);
        for (uint256 i; i < batches; i++) booked[recipient] += group.length;
    }
}
