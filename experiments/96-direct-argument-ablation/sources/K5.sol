// SPDX-License-Identifier: CC0-1.0
pragma solidity ^0.8.0;
contract Desk {
    Book public immutable book;
    mapping(address => mapping(address => bool)) public agents;
    constructor() { book = new Book(); }
    function permit(address agent, bool flag) external { agents[msg.sender][agent] = flag; }
    function choose(address holder, address recipient) external {
        require(msg.sender == holder || agents[holder][msg.sender]);
        book.designate(holder, recipient);
    }
}
contract Book {
    address public immutable desk;
    mapping(address => address) public editorOf;
    mapping(address => bytes32) public record;
    constructor() { desk = msg.sender; }
    function designate(address holder, address who) external { require(msg.sender == desk); editorOf[holder] = who; }
    function write(address holder, bytes32 content) external { require(msg.sender == editorOf[holder]); record[holder] = content; }
}
