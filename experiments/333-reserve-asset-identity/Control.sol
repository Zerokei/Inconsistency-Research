// SPDX-License-Identifier: MIT
pragma solidity ^0.8.17;

interface IAsset {
    function balanceOf(address who) external view returns (uint256);
    function transfer(address to, uint256 units) external returns (bool);
}
interface IQuote {
    function compute(uint256 reserve, uint256 units) external view returns (uint256);
    function convert(address asset, uint256 reserve, uint256 units) external view returns (uint256);
}
// A custody ledger supporting two ordinary settlement assets and one alternative
// which the issuer explicitly accepts at par for this fixture.
contract Reserves {
    address immutable alpha;
    address immutable beta;
    address immutable voucher;
    address immutable custodian;
    IQuote immutable calculator;
    mapping(address => bool) internal redeemable;
    mapping(address => uint256) internal stock;
    mapping(address => uint256) internal separate;
    constructor(address a, address b, address v, IQuote q) {
        redeemable[a]=true; redeemable[b]=true; redeemable[v]=true;
        alpha=a; beta=b; voucher=v; calculator=q; custodian=msg.sender;
    }
    function observe(address coin, address key) external {
        uint256 amount=IAsset(coin).balanceOf(address(this));
        if (coin == alpha || coin == beta) stock[key]+=amount;
        else separate[key]+=amount;
    }
    function normal(address coin,address key,uint256 units) external {
        require(coin == alpha || coin == beta);
        _pay(coin,key,units);
    }
    function _pay(address coin,address key,uint256 units) internal {
        uint256 due=calculator.compute(stock[key],units);
        stock[key]-=due;
        IAsset(coin).transfer(msg.sender,due);
    }
    function single(address key,uint256 units) external {
        _pay(alpha,key,units);
    }
    function manual(address coin,address key,uint256 units) external {
        require(msg.sender == custodian);
        _pay(coin,key,units);
    }
    function atPar(address coin,address key,uint256 units) external {
        require(coin == voucher);
        _pay(coin,key,units);
    }
    function registeredSettlement(address coin,address key,uint256 units) external {
        require(redeemable[coin]);
        _pay(coin,key,units);
    }
    function quotedConversion(address coin,address key,uint256 units) external {
        uint256 due=calculator.convert(coin,stock[key],units);
        stock[key]-=due;
        IAsset(coin).transfer(msg.sender,due);
    }
    function otherBook(address coin,address key,uint256 units) external {
        uint256 due=calculator.compute(separate[key],units);
        stock[key]-=due;
        IAsset(coin).transfer(msg.sender,due);
    }
    function differentKeys(address coin,address src,address dst,uint256 units) external {
        uint256 due=calculator.compute(stock[src],units);
        stock[dst]-=due;
        IAsset(coin).transfer(msg.sender,due);
    }
    function independentReads(address coin,address key,uint256 units) external {
        uint256 a=calculator.compute(stock[key],units);
        uint256 b=calculator.compute(stock[key],units);
        stock[key]-=a;
        IAsset(coin).transfer(msg.sender,b);
    }
    function disjoint(address coin,address key,uint256 units,bool debit) external {
        uint256 due=calculator.compute(stock[key],units);
        if (debit) stock[key]-=due;
        else IAsset(coin).transfer(msg.sender,due);
    }
}
