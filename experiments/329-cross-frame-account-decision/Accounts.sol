// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract Accounts {
    mapping(address => mapping(address => uint256)) public balances;
    address immutable service;
    constructor(address client) { service = client; }
    function reserve(address asset, address holder, uint256 n) external {
        require(msg.sender == service);
        balances[asset][holder] -= n;
        balances[asset][msg.sender] += n;
    }
}

contract Client {
    Accounts immutable book;
    mapping(address => mapping(address => uint256)) private recorded;
    constructor(Accounts a) { book = a; }

    function own(address asset, uint256 n) external {
        book.reserve(asset, msg.sender, n);
        recorded[msg.sender][asset] += n;
    }
    function beforeCall(address asset, address who, uint256 n) external {
        require(who == msg.sender);
        book.reserve(asset, who, n);
        recorded[who][asset] += n;
    }
    function afterCall(address asset, address who, uint256 n) external {
        book.reserve(asset, who, n);
        recorded[who][asset] += n;
        require(who == msg.sender);
    }
    function otherPath(address asset, uint256 n, bool take) external {
        if (take) book.reserve(asset, msg.sender, n);
        if (!take) recorded[msg.sender][asset] += n;
    }
    function otherAccount(address asset, address other, uint256 n) external {
        book.reserve(asset, msg.sender, n);
        recorded[other][asset] += n;
    }
    function otherAsset(address asset, address other, uint256 n) external {
        book.reserve(asset, msg.sender, n);
        recorded[msg.sender][other] += n;
    }
    function otherValue(address asset, uint256 n, uint256 separate) external {
        book.reserve(asset, msg.sender, n);
        recorded[msg.sender][asset] += separate;
    }
}
