// SPDX-License-Identifier: MIT
pragma solidity 0.8.10;

library Arithmetic {
    function first(uint256 a, uint256 b) internal pure returns (uint256) {
        if (b == 0) return a;
        unchecked { return a - b; }
    }

    function second(uint256 a, uint256 b) internal pure returns (uint256) {
        if (b == 0) return a;
        unchecked { return a - (b / 2); }
    }
}

contract Controls {
    using Arithmetic for uint256;
    mapping(address => uint256) private cells;

    function guarded(address owner, uint256 amount) external {
        require(cells[owner] >= amount);
        cells[owner] = cells[owner].first(amount);
    }

    function unrelatedGuard(address owner, address other, uint256 amount) external {
        require(cells[other] >= amount);
        cells[owner] = cells[owner].first(amount);
    }

    function differentKey(address owner, address other, uint256 amount) external {
        require(cells[other] >= amount);
        cells[owner] = cells[other].first(amount);
    }

    function applySecond(address owner, uint256 amount) external {
        require(cells[owner] >= amount);
        cells[owner] = cells[owner].second(amount);
    }
}
