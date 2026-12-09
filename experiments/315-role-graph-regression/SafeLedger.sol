// SPDX-License-Identifier: MIT
pragma solidity 0.8.17;

// Every move debits self, a holder who approved the caller, or an account under
// explicit administrator control. A holder can fund a balance without a prior move.
contract SafeLedger {
    mapping(address => mapping(address => uint256)) public units;
    mapping(address => mapping(address => uint256)) public ownerUnits;
    mapping(address => mapping(address => mapping(address => uint256))) public budget;
    mapping(address => mapping(address => mapping(address => bool))) public delegates;
    address public immutable administrator = msg.sender;

    function fund(address asset) external payable {
        units[asset][msg.sender] += msg.value;
        ownerUnits[msg.sender][asset] += msg.value;
    }

    function authorize(address asset, address delegate, uint256 amount, bool enabled) external {
        budget[asset][msg.sender][delegate] = amount;
        delegates[asset][msg.sender][delegate] = enabled;
    }

    function give(address asset, address to, uint256 n) external {
        units[asset][msg.sender] -= n;
        units[asset][to] += n;
    }

    function giveOwnerFirst(address asset, address to, uint256 n) external {
        ownerUnits[msg.sender][asset] -= n;
        ownerUnits[to][asset] += n;
    }

    function checkedIdentity(address asset, address from, uint256 n) external {
        require(from == msg.sender);
        units[asset][from] -= n;
        units[asset][msg.sender] += n;
    }

    function adminMove(address asset, address from, uint256 n) external {
        require(msg.sender == administrator);
        units[asset][from] -= n;
        units[asset][msg.sender] += n;
    }

    function delegated(address asset, address from, uint256 n) external {
        require(delegates[asset][from][msg.sender]);
        units[asset][from] -= n;
        units[asset][msg.sender] += n;
    }

    function metered(address asset, address from, uint256 n) external {
        budget[asset][from][msg.sender] -= n;
        units[asset][from] -= n;
        units[asset][msg.sender] += n;
    }

    function delegatedInCallerAsset(address from, uint256 n) external {
        require(delegates[msg.sender][from][msg.sender]);
        units[msg.sender][from] -= n;
        units[msg.sender][msg.sender] += n;
    }

    function meteredInCallerAsset(address from, uint256 n) external {
        budget[msg.sender][from][msg.sender] -= n;
        units[msg.sender][from] -= n;
        units[msg.sender][msg.sender] += n;
    }
}
