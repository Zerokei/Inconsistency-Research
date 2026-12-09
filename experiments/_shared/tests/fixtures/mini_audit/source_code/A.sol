// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;
contract A {
    address public owner;
    constructor() { owner = msg.sender; }
    function setOwner(address a) public { owner = a; }
}
