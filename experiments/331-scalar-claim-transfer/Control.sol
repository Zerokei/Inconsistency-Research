// SPDX-License-Identifier: MIT
pragma solidity ^0.8.17;

interface Asset {
    function transfer(address destination, uint256 units) external returns (bool);
    function transferFrom(address account, address destination, uint256 units) external returns (bool);
}

contract Accounts {
    address immutable first;
    address internal immutable second;
    Asset internal immutable token;
    uint256 internal potA;
    uint256 potB;
    uint256 activity;

    constructor(address a, address b, Asset asset) {
        first = a;
        second = b;
        token = asset;
    }

    function redeemFirst(uint256 units, address destination) external {
        require(msg.sender == first);
        potA = potA - units;
        require(token.transfer(destination, units));
    }

    function redeemSecond(uint256 units) external {
        require(msg.sender == second);
        potB -= units;
        require(token.transfer(msg.sender, units));
    }

    function authorized(uint256 units) external {
        require(msg.sender == first);
        potA -= units;
        potB += units;
    }

    function viaAliases(uint256 quantity, uint256 offset) external {
        require(msg.sender == first);
        uint256 copy = quantity;
        _move(copy, offset);
    }

    function _move(uint256 units, uint256 extra) internal {
        uint256 booked = units;
        potA = potA - booked + extra;
        potB = booked + potB;
    }

    function assigned(uint256 rate, uint256 units) external {
        require(msg.sender == first);
        uint256 accrued = units * rate;
        potA = potA - accrued;
        potB = accrued + potB;
    }

    function augmented(uint256 rate, uint256 units) external {
        require(msg.sender == first);
        uint256 accrued = units * rate;
        potA -= accrued;
        potB += accrued;
    }

    function replenished(uint256 units, uint256 extra) external {
        require(extra >= units);
        require(token.transferFrom(msg.sender, address(this), extra));
        potA = potA + extra - units;
        potB += units;
    }

    function funded(uint256 units, uint256 received) external {
        require(msg.sender == first);
        require(token.transferFrom(msg.sender, address(this), received));
        potA = potA + received - units;
        potB += units;
    }

    function authorizedWithCharge(uint256 units) external {
        require(msg.sender == first);
        require(token.transferFrom(msg.sender, address(this), units));
        potA -= units;
        potB += units;
    }

    function separatePaths(bool flag, uint256 units) external {
        require(msg.sender == first);
        if (flag) potA -= units;
        if (!flag) potB += units;
    }

    function historyOnly(uint256 units) external {
        require(msg.sender == first);
        potA -= units;
        activity += units;
    }

    function independent(uint256 debit, uint256 credit) external {
        require(msg.sender == first);
        potA -= debit;
        potB += credit;
    }
}

contract SharedAccounts is Accounts {
    constructor(address a,address b,Asset asset) Accounts(a,b,asset) {}

    function secondCanRedeemFirst(uint256 units) external {
        require(msg.sender == second);
        potA -= units;
        require(token.transfer(msg.sender, units));
    }
}
