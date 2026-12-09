pragma solidity 0.8.17;

interface IToken {
    function transferFrom(address from, address to, uint256 amount) external returns (bool);
    function allowance(address holder, address spender) external view returns (uint256);
    function balanceOf(address holder) external view returns (uint256);
}

contract Ledger {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    function moveSelf(address to, uint256 q) external {
        balanceOf[msg.sender] -= q;
        balanceOf[to] += q;
    }
    function moveApproved(address holder, address to, uint256 q) external {
        require(allowance[holder][msg.sender] >= q);
        allowance[holder][msg.sender] -= q;
        balanceOf[holder] -= q;
        balanceOf[to] += q;
    }
    function approve(address spender, uint256 q) external {
        allowance[msg.sender][spender] = q;
    }
}
contract Settlement {
    function pay(IToken asset, address holder, address receiver, uint256 q) external {
        if (holder != msg.sender) revert();
        require(asset.transferFrom(holder, receiver, q));
    }
}
