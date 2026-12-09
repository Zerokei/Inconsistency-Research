pragma solidity ^0.8.20;
contract ExampleVault {
    address public owner;
    constructor() { owner = msg.sender; }
    modifier onlyOwner() { require(msg.sender == owner); _; }
    function setOwner(address candidate) external { owner = candidate; }
    function release(address payable receiver) external onlyOwner {
        receiver.transfer(address(this).balance);
    }
    receive() external payable {}
}
