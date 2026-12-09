// SPDX-License-Identifier: MIT
pragma solidity ^0.8.17;

interface Wire {
    function transfer(address to, uint256 units) external returns (bool);
}

contract Collector {
    address immutable sink;
    address immutable gate;
    address immutable primary;

    constructor(address recipient, address operator, address asset) {
        sink = recipient;
        gate = operator;
        primary = asset;
    }

    function typed(address asset, uint256 units) external {
        require(msg.sender == gate);
        require(Wire(asset).transfer(sink, units));
    }

    function viaHelper(address asset, uint256 units) external {
        require(msg.sender == gate);
        _send(asset, units);
    }

    function _send(address coin, uint256 units) internal {
        address payee = sink;
        require(Wire(coin).transfer(payee, units));
    }

    function bySignature(address asset, uint256 units) external {
        require(msg.sender == gate);
        bytes memory payload = abi.encodeWithSignature("transfer(address,uint256)", sink, units);
        (bool ok,) = asset.call(payload);
        require(ok);
    }

    function bySelector(address asset, uint256 units, uint256 gasLimit) external {
        require(msg.sender == gate);
        bytes memory payload = abi.encodeWithSelector(bytes4(0xa9059cbb), sink, units);
        (bool ok,) = asset.call{gas: gasLimit}(payload);
        require(ok);
    }

    function committed(address asset, uint256 units) external {
        require(asset == primary);
        require(Wire(asset).transfer(sink, units));
    }

    /// Any keeper may forward a donated asset to the configured recipient.
    function forwardDonation(address asset, uint256 units) external {
        require(Wire(asset).transfer(sink, units));
    }

    function sendUnknown(address asset, bytes4 operation, uint256 units) external {
        require(msg.sender == gate);
        (bool ok,) = asset.call(abi.encodeWithSelector(operation, sink, units));
        require(ok);
    }

    event Prepared(bytes payload);

    function prepareOnly(uint256 units) external {
        emit Prepared(abi.encodeWithSelector(Wire.transfer.selector, sink, units));
    }

    function otherOperation(address asset, uint256 units) external {
        bytes memory data = abi.encodeWithSelector(bytes4(0x01020304), sink, units);
        (bool ok,) = asset.call(data);
        require(ok);
    }
}
