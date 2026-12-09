// SPDX-License-Identifier: CC0-1.0
pragma solidity ^0.8.0;
contract Desk {
    address public immutable editor;
    Book public immutable book;
    constructor() { editor = msg.sender; book = new Book(); }
    function choose(address agent) external {
        require(msg.sender != address(0));
        book.appoint(agent);
    }
}
contract Book {
    address public immutable desk;
    address public publisher;
    constructor() { desk = msg.sender; }
    function appoint(address who) external { require(msg.sender == desk); publisher = who; }
    bytes32 public document;
    function publish(bytes32 content) external { require(msg.sender == publisher); document = content; }
}
