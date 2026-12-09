// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract Control {
    mapping(address => uint256) public pending;
    uint256 public total;
    address public owner;

    constructor() { owner = msg.sender; }

    function assign(address user) external payable {
        pending[user] += msg.value;
        total += msg.value;
    }

    function clearOwn() external returns (uint256) {
        uint256 prior = pending[msg.sender];
        pending[msg.sender] = 0;
        total -= prior;
        return prior;
    }

    function clearAuthorized(address user) external returns (uint256) {
        require(msg.sender == owner);
        uint256 prior = pending[user];
        pending[user] = 0;
        total -= prior;
        return prior;
    }
}

// Anyone may drain a worker's public telemetry counter to produce a report.
// Counts are observations and confer no right to receive a payment or service.
contract PublicTelemetry {
    mapping(address => uint256) public samples;
    uint256 public outstanding;

    function record() external {
        ++samples[msg.sender];
        ++outstanding;
    }

    function collect(address worker) external returns (uint256) {
        uint256 prior = samples[worker];
        samples[worker] = 0;
        outstanding -= prior;
        return prior;
    }
}
