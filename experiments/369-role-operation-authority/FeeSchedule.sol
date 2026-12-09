pragma solidity ^0.8.0;

interface Asset {
    function transfer(address to, uint256 amount) external returns (bool);
}

contract FeeSchedule {
    Asset private asset;
    address private manager;
    mapping(address => bool) private members;

    constructor(Asset token) {
        asset = token;
        manager = msg.sender;
    }

    function setManager(address next) external {
        require(msg.sender == manager);
        manager = next;
    }

    function addMember(address account) external {
        require(msg.sender == manager);
        members[account] = true;
    }

    function pay(address to, uint256 amount, uint256 fee) external {
        if (members[msg.sender]) {
            asset.transfer(to, amount);
        } else {
            asset.transfer(to, amount - fee);
        }
    }
}
