// SPDX-License-Identifier: CC0-1.0
pragma solidity 0.8.25;

contract MarkBook {
    mapping(address => bool) public marked;

    function note(address subject) external {
        marked[subject] = true;
    }

    function first(address a, address b) external {
        require(a == msg.sender);
        marked[a] = true;
    }

    function second(address a, address b) external {
        require(b == msg.sender);
        marked[a] = true;
    }

    function afterWrite(address a) external {
        marked[a] = true;
        require(a == msg.sender);
    }
}
