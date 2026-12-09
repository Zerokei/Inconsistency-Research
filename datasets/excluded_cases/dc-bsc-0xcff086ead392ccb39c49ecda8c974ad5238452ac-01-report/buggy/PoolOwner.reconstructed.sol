// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.6;

/// @notice Selected-path semantic reconstruction, NOT recovered project source.
/// @dev Target: BSC 0x6863b549bf730863157318df4496eD111aDFA64f.
/// Only the owner getter, empty-calldata receive, and selector 0xbf699b4b are
/// reconstructed. Other Pool functions and constructor initialization are omitted.
/// This is not a complete Pool implementation or a deployment replacement.
/// Field names are analytical names; reserved fields align observed storage slots.
contract CarrotPoolOwnerReconstruction {
    uint256 private reservedSlot0;
    mapping(address => uint8) private authorizedCaller; // slot 1, low byte
    uint256 private reservedSlot2;
    uint8 private contractOwnerMode; // slot 3, low byte; sticky on this path
    uint256 private reservedSlot4;
    address private currentOwner; // slot 5, low 160 bits

    // Original selector 0x8da5cb5b: runtime 0x0133 -> 0x11d1.
    function owner() external view returns (address) {
        return currentOwner;
    }

    // Original dispatcher accepts empty calldata, including a nonzero value.
    receive() external payable {}

    // Preserve the observed selector without guessing its original function name.
    // The original nonpayable wrapper is at runtime 0x01c7-0x01ef.
    fallback() external {
        if (msg.sig != bytes4(0xbf699b4b)) {
            revert(); // Other nonempty selectors are outside this reconstruction.
        }
        // Require at least one ABI word and a canonical address (upper bits zero).
        // Trailing calldata is accepted, as in the observed ABI decoder.
        address newOwner = abi.decode(msg.data[4:], (address));
        _updateOwnerFromObservedSelector(newOwner);
    }

    // Reconstructed from runtime 0x18b7-0x1a7f, not a recovered original name.
    function _updateOwnerFromObservedSelector(address newOwner) internal {
        if (_hasCode(currentOwner)) {
            contractOwnerMode = 1;
        }

        if (contractOwnerMode != 0) {
            require(msg.sender == currentOwner);
        } else {
            require(msg.sender == currentOwner || authorizedCaller[msg.sender] != 0);
        }

        // The original path has no nonzero-address restriction and emits no event.
        // Address assignment preserves the other bits in storage slot 5.
        currentOwner = newOwner;
    }

    // Original EXTCODESIZE helper: runtime 0x1c0f-0x1c31.
    function _hasCode(address account) internal view returns (bool result) {
        uint256 size;
        assembly { size := extcodesize(account) }
        result = size > 0;
    }
}
