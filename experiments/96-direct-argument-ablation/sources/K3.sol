// SPDX-License-Identifier: CC0-1.0
pragma solidity ^0.8.0;
contract Desk {
    address public immutable editor;
    Book public immutable book;
    mapping(uint => mapping(address => bool)) public approved;
    constructor() { editor = msg.sender; book = new Book(); }
    function allow(uint section, address who, bool flag) external {
        require(msg.sender == editor); approved[section][who] = flag;
    }
    function choose(uint section, address agent) external {
        require(approved[section][agent]);
        book.appoint(section, agent);
    }
}
contract Book {
    address public immutable desk;
    mapping(uint => address) public publisher;
    mapping(uint => bytes32) public document;
    constructor() { desk = msg.sender; }
    function appoint(uint section, address who) external { require(msg.sender == desk); publisher[section] = who; }
    function publish(uint section, bytes32 content) external { require(msg.sender == publisher[section]); document[section] = content; }
}
