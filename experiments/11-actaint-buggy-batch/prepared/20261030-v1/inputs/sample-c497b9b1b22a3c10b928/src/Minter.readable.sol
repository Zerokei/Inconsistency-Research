// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.19;

// Runtime-based semantic reconstruction, not recovered project-authored source.
// BSC: 0x2e599883715D2f92468Fa5ae3F9aab4E930E3aC7.
// Original runtime SHA-256:
// 22ae89878782bb990dc3d3cfee1573ce54af081058d3fa5eb79945a5e2c76f73.
// Source identifiers are analytical names. The unknown getter keeps its selector.

interface ILandNFTMintTarget {
    function mint(address recipient, uint256 amount) external;
}

contract MinterReconstructed {
    address private _mint; // slot 0, low 160 bits
    uint160[] private _addressList; // slot 1; elements at keccak256(uint256(1))

    constructor(address mintTarget) {
        _mint = mintTarget;
    }

    function addressList(uint256 index) external view returns (uint160) {
        require(index < _addressList.length);
        return _addressList[index];
    }

    function mint(address[] memory recipients, uint256[] memory amounts) public {
        require(recipients.length == amounts.length, "length error");

        for (uint256 i = 0; i < recipients.length; i++) {
            ILandNFTMintTarget(_mint).mint(recipients[i], amounts[i]);
        }
    }

    // Original selector 0x8b7584a2: returns the address stored in slot 0.
    fallback() external {
        if (msg.sig == bytes4(0x8b7584a2)) {
            address target = _mint;
            assembly {
                mstore(0x00, target)
                return(0x00, 0x20)
            }
        }
        revert();
    }
}
