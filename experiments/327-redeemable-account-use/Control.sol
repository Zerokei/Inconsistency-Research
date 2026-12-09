// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

// Identical account storage in each deployment. Only the payment use differs.
contract AccountBook {
    mapping(address => uint256) internal samples;
    address private owner;
    constructor() { owner = msg.sender; }
    function add(address account, uint256 n) external { samples[account] += n; }
    function read(address account) external view returns (uint256) {
        return stored(account);
    }
    function stored(address who) internal view returns (uint256) { return samples[who]; }
    function remove(address who) external { samples[who] = 0; }
    function selfRemove() external { samples[msg.sender] = 0; }
    function ownedRemove(address who) external {
        require(owner == msg.sender);
        samples[who] = 0;
    }
}

contract PaymentToken {
    AccountBook private book = new AccountBook();
    mapping(address => uint256) public balances;
    function pay(address who) external {
        uint256 available = book.read(who);
        book.remove(who);
        move(who, available);
    }
    function move(address to,uint256 n) internal {
        balances[address(this)] -= n;
        balances[to] += n;
        emit Transfer(address(this), to, n);
    }
    event Transfer(address indexed from,address indexed to,uint256 value);
}
